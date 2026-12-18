"""
A time-limited topic focus for the story pickers (research.py long-form,
shorts.py Shorts).

Asked for on 2026-12-18: Nvidia videos get far more views than the rest, so
until FOCUS_UNTIL the pickers prefer Nvidia (products, news, its cloud, its
free models and offers) and AI model / AI software releases ("model X just
dropped, how it compares, what people say"). It is a mix, not Nvidia only
(their follow-up the same day): of the two long videos a day, one is
Nvidia/AI and the other a normal tech product; the Shorts are split about
half and half. On FOCUS_UNTIL it switches itself
off and picking goes back to normal, with nothing to remember to undo.

The fact rules do not change: a story still has to come from the fetched
headlines, and the writer still uses only what the fetched articles say.
"""
import re
from datetime import date, datetime, timezone

FOCUS_UNTIL = date(2027, 1, 1)   # first day back to normal topics

# Extra feeds read only while the focus is on.
FOCUS_FEEDS = {
    "NVIDIA Blog": "https://blogs.nvidia.com/feed/",
    "NVIDIA Newsroom": "https://nvidianews.nvidia.com/releases.xml",
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "OpenAI News": "https://openai.com/news/rss.xml",
}

_TERMS = re.compile(
    r"nvidia|geforce|\brtx\b|jensen huang|\bdgx\b|cuda|blackwell|"
    r"openai|\bgpt|chatgpt|anthropic|claude|gemini|\bgrok\b|\bxai\b|llama|deepseek|mistral|qwen|"
    r"\bllms?\b|\bai model|\bai\b",
    re.I)

NOTE = """
FOCUS FOR NOW (until {until}): this channel's Nvidia videos get far more views
than anything else, so strongly prefer, in this order:
1. Nvidia stories of any kind: new GPUs or devices, news and controversies,
   its cloud and AI services, free models or free offers it gives, and how to
   use them (a how-to is fine here if the articles give the real steps).
2. A new AI model or AI software that has REALLY been released (the headline
   or article says it launched, not a rumor), e.g. a new GPT, Gemini, Claude
   or open model: what it is, how it compares, what people are saying.
3. Other AI hardware or chip news.
Treat the model, service or chip as the "product". Only if NO headline fits
these, pick a normal story. Never call something released unless the
headlines say it was."""


PRODUCT_NOTE = """
TODAY'S MIX: this video must be a normal consumer tech PRODUCT (phone, Mac or
PC, tablet, camera, wearable, console, accessory). Do NOT pick an Nvidia or
AI-model story for this one; the channel's other video today covers that."""

SHORTS_NOTE = """
MIX: make about half of the stories fit the focus below and the rest normal
consumer tech products (phones, Macs, PCs, cameras, wearables, consoles).
""" + NOTE


def active(today: date = None) -> bool:
    return (today or datetime.now(timezone.utc).date()) < FOCUS_UNTIL


def note(today: date = None) -> str:
    return NOTE.format(until=FOCUS_UNTIL.isoformat()) if active(today) else ""


def shorts_note(today: date = None) -> str:
    return SHORTS_NOTE.format(until=FOCUS_UNTIL.isoformat()) if active(today) else ""


def longform_wants_focus(history: list[dict], today: date = None) -> bool:
    """The day's first Nvidia/AI long video is made by whichever slot runs
    first; once one is up today, the next long video is a normal product."""
    day = today or datetime.now(timezone.utc).date()
    if not active(day):
        return False
    return not any(h.get("date") == day.isoformat() and h.get("video_id")
                   and matches({"title": f"{h.get('product', '')} {h.get('title', '')}"})
                   for h in history)


def pick_note(focus_on: bool, today: date = None) -> str:
    if not active(today):
        return ""
    return note(today) if focus_on else PRODUCT_NOTE


def feeds(today: date = None) -> dict:
    return dict(FOCUS_FEEDS) if active(today) else {}


def matches(item: dict) -> bool:
    return bool(_TERMS.search(f"{item.get('title', '')} {item.get('summary', '')[:200]}"))


def first(headlines: list[dict], today: date = None) -> list[dict]:
    """Focus headlines first (order kept inside each group), so they are not
    cut off by the pickers' 150-headline limit. Unchanged once the focus ends."""
    if not active(today):
        return headlines
    return [h for h in headlines if matches(h)] + [h for h in headlines if not matches(h)]
