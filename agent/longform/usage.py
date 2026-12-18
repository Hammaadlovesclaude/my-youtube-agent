"""
Daily spend caps for every free service the long-form pipeline calls.

Each provider gets a cap well under its published free allowance, so one
video a day can never use up a quota another project (or tomorrow's run)
needs. When a cap is reached the caller falls back to the next provider
instead of making the call.

Free allowances checked 2026-12-14:
  Gemini API free tier      per-model RPD shown in AI Studio, two keys; a video with motion graphics
                            makes ~15-20 calls and retries count too, so 2 videos/day needs headroom
                            (long-form + 2 standalone Shorts), far under it
  OpenRouter :free models   50 requests/day without credits
  Cloudflare Workers AI     10,000 neurons/day (FLUX schnell ~58-154 per image)
  Pollinations              1 image / 45 s per IP, no daily cap published
  Pexels                    200 requests/hour, 20,000/month
  Openverse                 anonymous, rate-limited per IP (no key)
The ledger lives in data/longform_usage.json and is committed by the workflow.
"""
import json
import os
from datetime import datetime, timezone

PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "longform_usage.json")

CAPS = {
    "gemini_text": int(os.getenv("CAP_GEMINI_TEXT", "400")),
    "openrouter": int(os.getenv("CAP_OPENROUTER", "10")),
    "cloudflare_image": int(os.getenv("CAP_CLOUDFLARE_IMAGE", "30")),
    "pollinations": int(os.getenv("CAP_POLLINATIONS", "15")),
    "pexels": int(os.getenv("CAP_PEXELS", "40")),
    "openverse": int(os.getenv("CAP_OPENVERSE", "80")),
    "gemini_tts": int(os.getenv("CAP_GEMINI_TTS", "0")),
    # The explainer's own share of gemini_text (agent/explainer/budget.py); its calls are counted in both. 30, not 15:
    # the first live run spent 15 attempts (busy models and retries) for 4 answers.
    "explainer_gemini": int(os.getenv("CAP_EXPLAINER_GEMINI", "30")),
    # News sites' photo-library searches (not an API with a quota; kept polite).
    "media_library": int(os.getenv("CAP_MEDIA_LIBRARY", "300")),
}
KEEP_DAYS = 30


class CapReached(RuntimeError):
    pass


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _load() -> dict:
    try:
        with open(PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    days = sorted(data)[-KEEP_DAYS:]
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({d: data[d] for d in days}, f, indent=2, sort_keys=True)
    os.replace(tmp, PATH)


def used(provider: str) -> int:
    return int(_load().get(_today(), {}).get(provider, 0))


def remaining(provider: str) -> int:
    return max(0, CAPS.get(provider, 0) - used(provider))


def take(provider: str, n: int = 1) -> None:
    """Books n calls, or raises CapReached without booking."""
    if used(provider) + n > CAPS.get(provider, 0):
        raise CapReached(f"{provider}: daily cap {CAPS.get(provider, 0)} reached")
    data = _load()
    day = data.setdefault(_today(), {})
    day[provider] = day.get(provider, 0) + n
    _save(data)


def summary() -> str:
    return ", ".join(f"{p} {used(p)}/{c}" for p, c in CAPS.items() if c)
