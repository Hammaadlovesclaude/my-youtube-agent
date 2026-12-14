"""
Free text-model access for the long-form pipeline: Gemini first, OpenRouter
as the fallback. No Claude dependency, so a hit Claude usage limit cannot stop
a run.

Keys (GitHub Actions secrets):
  GEMINI_API_KEY      aistudio.google.com -> Get API key (free tier)
  OPENROUTER_API_KEY  openrouter.ai/keys (optional fallback, free models)

The model chain is tried in order. A model that is unknown, over quota or
overloaded is skipped and the next one is asked; only when every provider has
failed does generate() raise. Free-tier quotas reset at midnight Pacific.
"""
import json
import os
import re
import time

import requests

from .longform import usage

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Free on the Gemini API free tier as of 2026-12 (aistudio.google.com/docs/pricing).
# Override with GEMINI_MODELS="a,b,c".
DEFAULT_GEMINI_MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-2.5-flash-lite")
# openrouter/free routes to whichever free model is up right now.
DEFAULT_OPENROUTER_MODELS = ("openrouter/free",)

# HTTP statuses that mean "try the next model", not "the request is wrong".
_SKIP_STATUSES = {404, 408, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """Every configured provider failed."""


def _models(env: str, default: tuple[str, ...]) -> list[str]:
    raw = os.getenv(env, "")
    return [m.strip() for m in raw.split(",") if m.strip()] or list(default)


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("OPENROUTER_API_KEY"))


def _gemini(model: str, prompt: str, system: str, want_json: bool,
            temperature: float, timeout: int) -> str:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if want_json:
        body["generationConfig"]["responseMimeType"] = "application/json"
    r = requests.post(GEMINI_URL.format(model=model),
                      params={"key": os.environ["GEMINI_API_KEY"]},
                      json=body, timeout=timeout)
    if r.status_code != 200:
        raise _HTTPFailure(r.status_code, r.text[:300])
    data = r.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as e:
        raise _HTTPFailure(503, f"no candidates: {str(data)[:300]}") from e
    # Thinking models can return a thought part first; keep only answer text.
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _openrouter(model: str, prompt: str, system: str, want_json: bool,
                temperature: float, timeout: int) -> str:
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}]
    body = {"model": model, "messages": messages, "temperature": temperature}
    if want_json:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(OPENROUTER_URL, json=body, timeout=timeout, headers={
        "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}",
        "X-Title": "yt-longform-agent",
    })
    if r.status_code != 200:
        raise _HTTPFailure(r.status_code, r.text[:300])
    return r.json()["choices"][0]["message"]["content"] or ""


class _HTTPFailure(RuntimeError):
    def __init__(self, status: int, text: str):
        super().__init__(f"HTTP {status}: {text}")
        self.status = status


def parse_json(text: str):
    """Parses a model's JSON answer, tolerating a ```json fence or prose
    around the object."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
        end = max(text.rfind("}"), text.rfind("]"))
        if start < 0 or end <= start:
            raise
        return json.loads(text[start:end + 1])


def generate(prompt: str, system: str = "", want_json: bool = False,
             temperature: float = 0.7, timeout: int = 240):
    """Returns the first successful answer (parsed when want_json)."""
    chain = []
    if os.getenv("GEMINI_API_KEY"):
        chain += [("gemini", m, _gemini) for m in _models("GEMINI_MODELS", DEFAULT_GEMINI_MODELS)]
    if os.getenv("OPENROUTER_API_KEY"):
        chain += [("openrouter", m, _openrouter)
                  for m in _models("OPENROUTER_MODELS", DEFAULT_OPENROUTER_MODELS)]
    if not chain:
        raise LLMError("No GEMINI_API_KEY or OPENROUTER_API_KEY is set.")

    errors = []
    for provider, model, call in chain:
        cap = "gemini_text" if provider == "gemini" else "openrouter"
        for attempt in range(2):
            try:
                usage.take(cap)
            except usage.CapReached as e:
                errors.append(str(e))
                break
            try:
                text = call(model, prompt, system, want_json, temperature, timeout)
                if not text.strip():
                    raise _HTTPFailure(503, "empty answer")
                result = parse_json(text) if want_json else text
                print(f"[llm] answered by {provider}:{model}")
                return result
            except _HTTPFailure as e:
                errors.append(f"{provider}:{model}: {e}")
                if e.status not in _SKIP_STATUSES:
                    break  # a 400/401/403 will not heal on retry
                if e.status == 429 or attempt:
                    break  # quota: move to the next model straight away
                time.sleep(5)
            except (json.JSONDecodeError, ValueError) as e:
                errors.append(f"{provider}:{model}: unparseable JSON: {e}")
            except requests.RequestException as e:
                errors.append(f"{provider}:{model}: {type(e).__name__}: {e}")
                time.sleep(3)
    raise LLMError("Every model failed:\n  " + "\n  ".join(errors[-8:]))
