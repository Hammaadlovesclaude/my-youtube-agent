"""
One Gemini vision call that says what each picture really shows. Alt text and
titles lie (an "S26 Ultra" upload can be a case, a chart or an FCC table), so
pictures are checked before they go on screen. Free tier: one request per
batch of up to 24 small thumbnails.
"""
import io
import os

import requests
from PIL import Image

from .. import llm
from . import news

KEEP_KINDS = {"photo", "render", "cad", "dummy"}
PROMPT = """These are {n} pictures, in order (picture 0 first){about}.
For EACH picture return JSON: a list of
{{"id": 0, "kind": "photo|render|cad|dummy|screenshot|document|chart|logo|person|accessory|other",
  "device": true, "shows": "what is visible, under 12 words"}}
photo = a real photo of a device; render = an official or leaked product render;
cad = a technical drawing of a device; dummy = a dummy unit, mock-up or leaked case
that shows the shape of an unreleased device; accessory = a case, cable or other
add-on on its own that is not a leak; device = true when the {thing} itself (or its
leaked render, CAD or dummy) is clearly visible and large."""


def thumb(source) -> bytes | None:
    """512 px JPEG of a URL or local file."""
    try:
        if isinstance(source, str) and source.startswith("http"):
            r = requests.get(source, headers={"User-Agent": news.USER_AGENT}, timeout=30)
            r.raise_for_status()
            data = r.content
        else:
            with open(source, "rb") as f:
                data = f.read()
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((512, 512))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=80)
        return out.getvalue()
    except Exception as e:  # noqa: BLE001
        print(f"[vision] unreadable picture {str(source)[:80]}: {type(e).__name__}")
        return None


def check(thumbs: list[bytes], about: str = "") -> list[dict] | None:
    """Verdict per thumbnail (same order), or None when no check was possible
    (no key, quota used up, model error): callers then keep everything."""
    if not thumbs or not os.getenv("GEMINI_API_KEY"):
        return None
    try:
        out = llm.generate(PROMPT.format(n=len(thumbs), about=f", meant to show the {about}" if about else "",
                                         thing=about or "product"),
                           want_json=True, temperature=0.1, images=thumbs[:24])
    except llm.LLMError as e:
        print(f"[vision] check skipped: {str(e)[:160]}")
        return None
    if isinstance(out, dict):
        out = next((v for v in out.values() if isinstance(v, list)), [])
    by_id = {v.get("id"): v for v in out if isinstance(v, dict)}
    return [by_id.get(n, {}) for n in range(len(thumbs))]


def keep(verdict: dict) -> bool:
    if not verdict:
        return True  # not judged: benefit of the doubt
    return str(verdict.get("kind", "")).lower() in KEEP_KINDS and verdict.get("device", True) is not False


MANY_PROMPT = """These are {n} pictures, in order (picture 0 first). Each was found as
a picture of a specific product:
{expected}
For EACH picture return JSON: a list of
{{"id": 0, "kind": "photo|render|cad|dummy|screenshot|document|chart|logo|person|accessory|other",
  "device": true, "shows": "what is visible, under 12 words"}}
photo = a real photo of a device; render = an official or leaked product render;
cad = a technical drawing of a device; dummy = a dummy unit, mock-up or leaked case
that shows the shape of an unreleased device; accessory = a case, cable or add-on on
its own that is not a leak; device = true only when a device (or its leaked render,
CAD or dummy) that could be the expected product is clearly visible and large (not a
different kind of product, not a tiny corner)."""


def check_many(thumbs: list[bytes], expected: list[str]) -> list[dict] | None:
    """Like check(), with the product each picture is supposed to show."""
    if not thumbs or not os.getenv("GEMINI_API_KEY"):
        return None
    lines = "\n".join(f"picture {n}: {e}" for n, e in enumerate(expected))
    try:
        out = llm.generate(MANY_PROMPT.format(n=len(thumbs), expected=lines), want_json=True,
                           temperature=0.1, images=thumbs, timeout=300)
    except llm.LLMError as e:
        print(f"[vision] check skipped: {str(e)[:160]}")
        return None
    if isinstance(out, dict):
        out = next((v for v in out.values() if isinstance(v, list)), [])
    by_id = {v.get("id"): v for v in out if isinstance(v, dict)}
    return [by_id.get(n, {}) for n in range(len(thumbs))]
