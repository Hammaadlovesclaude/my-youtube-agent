"""Wikipedia as the only source of facts: article text via the MediaWiki API, politely paced."""
import re
import time

import requests

from ..longform.media import MEDIA_UA

API = "https://en.wikipedia.org/w/api.php"
SPACING = 1.1                    # seconds between requests (Wikimedia answers 429 to anything faster)
BACKOFF = (3, 8, 20, 45)
MAIN_CHARS, RELATED_CHARS = 24000, 8000
CUT = ("References", "External links", "See also", "Notes", "Further reading", "Citations", "Bibliography",
       "Footnotes", "Sources")
_last = [0.0]


def api(params: dict) -> dict:
    """One API call, spaced and retried with backoff on 429 / 5xx."""
    params = {"format": "json", "formatversion": 2, "maxlag": 5, **params}
    err = None
    for wait in (0,) + BACKOFF:
        if wait:
            time.sleep(wait)
        gap = _last[0] + SPACING - time.monotonic()
        if gap > 0:
            time.sleep(gap)
        _last[0] = time.monotonic()
        try:
            r = requests.get(API, params=params, headers={"User-Agent": MEDIA_UA}, timeout=30)
        except requests.RequestException as e:
            err = e
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            err = RuntimeError(f"HTTP {r.status_code}")
            retry = r.headers.get("Retry-After", "")
            if retry.isdigit():
                time.sleep(min(int(retry), 60))
            continue
        r.raise_for_status()
        data = r.json()
        if data.get("error", {}).get("code") == "maxlag":
            err = RuntimeError("maxlag")
            continue
        return data
    raise RuntimeError(f"Wikipedia API failed: {err}")


def clean(text: str) -> str:
    """Wiki-format plain text -> readable text without the reference sections."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^=+\s*(.*?)\s*=+$", line)
        if m:
            if m.group(1) in CUT:
                break
            out.append(f"\n{m.group(1)}")
        elif line.strip():
            out.append(line.strip())
    return "\n".join(out).strip()


def article(title: str) -> dict | None:
    """{title, url, text} for an English Wikipedia article (redirects followed), or None."""
    data = api({"action": "query", "prop": "extracts|info", "explaintext": 1, "exsectionformat": "wiki",
                "redirects": 1, "inprop": "url", "titles": title})
    pages = data.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing") or not pages[0].get("extract"):
        return None
    p = pages[0]
    return {"title": p["title"], "url": p.get("fullurl") or f"https://en.wikipedia.org/wiki/{p['title'].replace(' ', '_')}",
            "text": clean(p["extract"])}


def popular_links(main: dict, limit: int = 4) -> list[str]:
    """Linked articles the main text mentions most often (fallback when the model's related titles fail)."""
    data = api({"action": "query", "prop": "links", "pllimit": "max", "plnamespace": 0, "titles": main["title"]})
    links = (data.get("query", {}).get("pages") or [{}])[0].get("links", [])
    low = main["text"].lower()
    scored = sorted(((low.count(l["title"].lower()), l["title"]) for l in links if len(l["title"]) > 3), reverse=True)
    return [t for n, t in scored if n >= 2][:limit]


def gather(main_title: str, related: list[str]) -> list[dict]:
    """The main article plus 2-4 related ones, text trimmed. Raises if the main article is missing."""
    main = article(main_title)
    if not main:
        raise RuntimeError(f"Wikipedia has no article {main_title!r}")
    main["text"] = main["text"][:MAIN_CHARS]
    sources, seen = [main], {main["title"]}

    def add(titles):
        for t in titles:
            if len(sources) >= 5:
                return
            a = article(t)
            if a and a["title"] not in seen and len(a["text"]) > 1500:
                a["text"] = a["text"][:RELATED_CHARS]
                sources.append(a)
                seen.add(a["title"])

    add(related)
    if len(sources) < 3:
        add(popular_links(main))
    return sources


def source_block(sources: list[dict]) -> str:
    return "\n\n".join(f"=== SOURCE: Wikipedia article \"{s['title']}\" ===\n{s['text']}" for s in sources)
