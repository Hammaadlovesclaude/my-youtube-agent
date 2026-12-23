"""
Free text-model access for the long-form pipeline: Gemini first, OpenRouter
as the fallback. No Claude dependency, so a hit Claude usage limit cannot stop
a run.

Keys (GitHub Actions secrets):
  GEMINI_API_KEY      aistudio.google.com -> Get API key (free tier)
  GEMINI_API_KEY_2    optional backup key from a second Google account; its
                      models are asked after the first key's all failed
  OPENROUTER_API_KEY  openrouter.ai/keys (optional fallback, free models)

The model chain is tried in order. A model that is unknown, over quota or
overloaded is skipped and the next one is asked; only when every provider has
failed does generate() raise. Free-tier quotas reset at midnight Pacific.
"""
import base64
import functools
import json
import os
import re
import time

import requests

from .longform import usage

# Interactions API: keys made since late 2026 get 404 from models/{model}:generateContent.
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Free on the Gemini API free tier as of 2026-12 (aistudio.google.com/docs/pricing).
# Override with GEMINI_MODELS="a,b,c".
DEFAULT_GEMINI_MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.5-flash-lite")
# openrouter/free routes to whichever free model is up right now.
DEFAULT_OPENROUTER_MODELS = ("openrouter/free",)
# Models that can look at pictures (Hydrogen is text and code only).
# Override with GEMINI_VISION_MODELS="a,b".
DEFAULT_GEMINI_VISION_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")

# HTTP statuses that mean "try the next model", not "the request is wrong".
_SKIP_STATUSES = {404, 408, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """Every configured provider failed."""


def _models(env: str, default: tuple[str, ...]) -> list[str]:
    raw = os.getenv(env, "")
    return [m.strip() for m in raw.split(",") if m.strip()] or list(default)


def _gemini_keys() -> list[str]:
    keys = []
    for env in ("GEMINI_API_KEY", "GEMINI_API_KEY_2"):
        k = os.getenv(env, "").strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def available() -> bool:
    return bool(_gemini_keys() or os.getenv("OPENROUTER_API_KEY"))


def _gemini(model: str, prompt: str, system: str, want_json: bool,
            temperature: float, timeout: int, images: list[bytes] = None, key: str = None,
            schema: dict = None) -> str:
    # want_json alone changes nothing here (parse_json tolerates fenced or wrapped JSON); a `schema` makes the
    # server produce valid JSON of that shape, which the small models do not manage on their own for long answers.
    parts = [{"type": "text", "text": prompt}] + [
        {"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}
        for b in images or []]
    body = {"model": model, "input": parts if images else prompt,
            "generation_config": {"temperature": temperature}}
    if system:
        body["system_instruction"] = system
    headers = {"x-goog-api-key": key or os.environ["GEMINI_API_KEY"]}
    if schema:
        body["response_format"] = {"type": "text", "mime_type": "application/json", "schema": schema}
        headers["Api-Revision"] = "2026-05-20"
    r = requests.post(GEMINI_URL, headers=headers, json=body, timeout=timeout)
    if r.status_code != 200:
        raise _HTTPFailure(r.status_code, r.text[:300])
    data = r.json()
    # Thought steps come first; keep only the model's answer text.
    text = "".join(c.get("text", "") for step in data.get("steps", [])
                   if step.get("type") == "model_output" for c in step.get("content", []))
    if not text:
        raise _HTTPFailure(503, f"no model_output: {str(data)[:300]}")
    return text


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


class _OutOfAttempts(Exception):
    pass


# (provider, model) pairs that answered "requests per day" 429 in this process. Asking them again cannot work before
# the midnight-Pacific reset, and every ask costs a ledger entry.
_DAY_SPENT: set = set()
# (provider, model) -> time.monotonic() until which it is passed over, after it was busy twice in one call. Without
# this every call of a run first spends two entries (and minutes) on the same overloaded model.
_BUSY_UNTIL: dict = {}
BUSY_SECONDS = 600


def _keep_bad_reply(provider: str, model: str, text: str) -> None:
    """Saves an unparseable answer when LLM_DEBUG_DIR is set, so the failure can be studied without new calls."""
    folder = os.getenv("LLM_DEBUG_DIR")
    if not folder:
        return
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"reply_{len(os.listdir(folder)):02d}_{provider}_{model}.txt".replace("/", "_")), "w") as f:
            f.write(text)
    except OSError as e:
        print(f"[llm] could not save the bad reply: {e}")


def generate(prompt: str, system: str = "", want_json: bool = False,
             temperature: float = 0.7, timeout: int = 240, images: list[bytes] = None,
             meter: dict = None, schema: dict = None):
    """Returns the first successful answer (parsed when want_json). `images`
    (JPEG bytes) go only to Gemini models that can see. `meter` ({"left": n}) caps
    how many ledger-counted attempts this call may make, across every model and
    retry; the caller reads what is left afterwards. `schema` (JSON Schema) is enforced
    by Gemini; a model that refuses the schema is asked again without it."""
    chain = []
    models = (_models("GEMINI_VISION_MODELS", DEFAULT_GEMINI_VISION_MODELS) if images
              else _models("GEMINI_MODELS", DEFAULT_GEMINI_MODELS))
    for n, key in enumerate(_gemini_keys(), 1):
        name = "gemini" if n == 1 else f"gemini{n}"
        chain += [(name, m, functools.partial(_gemini, key=key)) for m in models]
    if os.getenv("OPENROUTER_API_KEY") and not images:
        chain += [("openrouter", m, _openrouter)
                  for m in _models("OPENROUTER_MODELS", DEFAULT_OPENROUTER_MODELS)]
    if not chain:
        raise LLMError("No GEMINI_API_KEY or OPENROUTER_API_KEY is set.")

    errors = []
    for wait in (0, 45, 120, 240):
        if wait:
            # Busy models (503) usually recover within minutes; a daily cap (429) does not.
            print(f"[llm] every model was busy; trying again in {wait} s")
            time.sleep(wait)
        # Overloaded models are passed over on the first round while another one is left to ask.
        now = time.monotonic()
        rested = [c for c in chain if _BUSY_UNTIL.get(c[:2], 0) <= now and c[:2] not in _DAY_SPENT]
        try:
            result, busy = _try_chain(rested if rested and not wait else chain, prompt, system, want_json, temperature, timeout, images, errors, meter,
                                      schema)
        except _OutOfAttempts:
            errors.append("attempt budget for this call used up")
            break
        if result is not _NONE:
            return result
        passed_over = not wait and any(c[:2] not in _DAY_SPENT for c in chain if c not in rested)
        if not busy and not passed_over:
            break
    raise LLMError("Every model failed:\n  " + "\n  ".join(errors[-8:]))


_NONE = object()


def _try_chain(chain, prompt, system, want_json, temperature, timeout, images, errors, meter=None,
               schema=None):
    """(answer, False) on success; (_NONE, busy) otherwise, busy = some model failed in a way that can heal."""
    busy = False
    for provider, model, call in chain:
        if (provider, model) in _DAY_SPENT:
            errors.append(f"{provider}:{model}: daily free quota already used up")
            continue
        cap = "gemini_text" if provider.startswith("gemini") else "openrouter"
        extra = {"schema": schema} if schema and provider.startswith("gemini") else {}
        if images:
            extra["images"] = images
        for attempt in range(2):
            if meter is not None and meter["left"] <= 0:
                raise _OutOfAttempts
            try:
                usage.take(cap)
            except usage.CapReached as e:
                errors.append(str(e))
                break
            if meter is not None:
                meter["left"] -= 1
            try:
                text = call(model, prompt, system, want_json, temperature, timeout, **extra)
                if not text.strip():
                    raise _HTTPFailure(503, "empty answer")
                try:
                    result = parse_json(text) if want_json else text
                except ValueError:
                    _keep_bad_reply(provider, model, text)
                    raise
                print(f"[llm] answered by {provider}:{model}")
                return result, False
            except _HTTPFailure as e:
                errors.append(f"{provider}:{model}: {e}")
                print(f"[llm] {provider}:{model}: {str(e)[:200]}")
                if e.status == 400 and extra.pop("schema", None):
                    print(f"[llm] {provider}:{model} refused the JSON schema; asking without it: {str(e)[:200]}")
                    continue
                if e.status not in _SKIP_STATUSES:
                    break  # a 400/401/403 will not heal on retry
                if e.status == 429:
                    if "per day" in str(e).lower():
                        _DAY_SPENT.add((provider, model))
                    break  # quota: move to the next model straight away
                busy = True
                if attempt:
                    _BUSY_UNTIL[(provider, model)] = time.monotonic() + BUSY_SECONDS
                    break
                time.sleep(5)
            except (json.JSONDecodeError, ValueError) as e:
                errors.append(f"{provider}:{model}: unparseable JSON: {e}")
                print(f"[llm] {provider}:{model}: unparseable JSON: {e}")
            except requests.RequestException as e:
                errors.append(f"{provider}:{model}: {type(e).__name__}: {e}")
                print(f"[llm] {provider}:{model}: {type(e).__name__}")
                busy = True
                if attempt:
                    _BUSY_UNTIL[(provider, model)] = time.monotonic() + BUSY_SECONDS
                time.sleep(3)
    return _NONE, busy
