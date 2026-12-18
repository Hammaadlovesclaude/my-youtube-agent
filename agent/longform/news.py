"""
Tech news intake: RSS from rumor and news sites, then the full text of the
articles a story is built on.

Nothing here calls a model. The research step (research.py) is only allowed
to cite URLs this module actually fetched, which is what keeps a leak video
attributed to a real report instead of to the model's imagination.
"""
import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

import requests

from . import focus

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

# Name shown on screen and in narration -> feed. Rumor sites are included on
# purpose: leaks are the format. Their claims are labelled RUMOR, not stated.
FEEDS = {
    "MacRumors": "https://feeds.macrumors.com/MacRumors-Front",
    "9to5Mac": "https://9to5mac.com/feed/",
    "AppleInsider": "https://appleinsider.com/rss/news/",
    "9to5Google": "https://9to5google.com/feed/",
    "The Verge": "https://www.theverge.com/rss/index.xml",
    "Engadget": "https://www.engadget.com/rss.xml",
    "Fuji Rumors": "https://www.fujirumors.com/feed/",
    "Nikon Rumors": "https://nikonrumors.com/feed/",
    "Sony Alpha Rumors": "https://www.sonyalpharumors.com/feed/",
    "Android Authority": "https://www.androidauthority.com/feed/",
    "Tom's Hardware": "https://www.tomshardware.com/feeds/all",
}

# Manufacturer press domains. Images linked from these pages are press
# material made for media use; they are what the "product" shots draw on.
OFFICIAL_DOMAINS = (
    "apple.com", "news.samsung.com", "samsung.com", "fujifilm-x.com",
    "fujifilm.com", "nikon.com", "nikonusa.com", "sony.com", "sony.net",
    "blog.google", "store.google.com", "canon.com", "usa.canon.com",
    "microsoft.com", "news.microsoft.com", "oneplus.com", "nothing.tech",
    "dji.com", "garmin.com", "meta.com", "nvidia.com", "amd.com", "intel.com",
    "qualcomm.com", "xiaomi.com", "mi.com", "asus.com", "lenovo.com",
)

ATOM = "{http://www.w3.org/2005/Atom}"


def _get(url: str, timeout: int = 25) -> requests.Response:
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout,
                     allow_redirects=True)
    r.raise_for_status()
    return r


# Free, keyless reader (rate-limited, ~20 requests/min) that fetches a page
# from its own servers; used only for sites that block datacenter IPs.
READER_URL = "https://r.jina.ai/"


def _get_via_reader(url: str, timeout: int = 60) -> str:
    print(f"[news] {urlparse(url).hostname} blocked us; fetching through the reader")
    r = requests.get(READER_URL + url, headers={"X-Return-Format": "html"}, timeout=timeout)
    r.raise_for_status()
    return r.text


def strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript|svg|figure|nav|footer|aside|form)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def _date(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        d = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_feed(xml_text: str, source: str) -> list[dict]:
    """RSS 2.0 or Atom -> [{source,title,url,published,summary}]."""
    try:
        root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        return []
    items = []
    for it in root.iter("item"):
        items.append({
            "source": source,
            "title": html.unescape((it.findtext("title") or "").strip()),
            "url": (it.findtext("link") or "").strip(),
            "published": _date(it.findtext("pubDate")),
            "summary": strip_html(it.findtext("description") or "")[:600],
        })
    for it in root.iter(f"{ATOM}entry"):
        link = next((l.get("href") for l in it.findall(f"{ATOM}link")
                     if l.get("rel", "alternate") == "alternate"), "")
        items.append({
            "source": source,
            "title": html.unescape((it.findtext(f"{ATOM}title") or "").strip()),
            "url": link or "",
            "published": _date(it.findtext(f"{ATOM}updated") or it.findtext(f"{ATOM}published")),
            "summary": strip_html(it.findtext(f"{ATOM}summary") or it.findtext(f"{ATOM}content") or "")[:600],
        })
    return [i for i in items if i["title"] and i["url"].startswith("http")]


def recent_headlines(days: int = 4, feeds: dict = None) -> list[dict]:
    """Every feed item from the last `days`, newest first. A dead feed is
    skipped, not fatal: one site down must not cost the day's video."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    items = []
    for source, url in (feeds or {**FEEDS, **focus.feeds()}).items():
        try:
            items += parse_feed(_get(url).text, source)
        except Exception as e:  # noqa: BLE001
            print(f"[news] feed {source} skipped: {type(e).__name__}: {e}")
    fresh = [i for i in items if i["published"] is None or i["published"] >= cutoff]
    seen, unique = set(), []
    for i in sorted(fresh, key=lambda i: i["published"] or cutoff, reverse=True):
        if i["url"] not in seen:
            seen.add(i["url"])
            unique.append(i)
    return unique


def _meta(html_text: str, prop: str) -> str:
    m = re.search(rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)',
                  html_text, re.I) or re.search(
        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
        html_text, re.I)
    return html.unescape(m.group(1)) if m else ""


def is_official(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


_SKIP_IMG = ("gravatar", "avatar", "logo", "icon", "sprite", "favicon", "badge", "emoji",
             "/static/", "1x1", "pixel", "placeholder", "google_", "google-", "/authors/")


def article_images(page: str, body: str, url: str, limit: int = 10) -> list[dict]:
    """Photos inside an article with the words that describe them (alt text,
    caption or file name). These are the shots leak channels use: the device
    itself, leaked renders and CAD, official teasers."""
    site = (urlparse(url).hostname or "").removeprefix("www.")
    found: list[dict] = []

    def add(src: str, text: str):
        src = urljoin(url, html.unescape(src.strip()))
        low = urlparse(src).path.lower()
        if not re.search(r"\.(jpe?g|png|webp)$", low) or any(b in low for b in _SKIP_IMG):
            return
        # WordPress serves resized copies like name-300x200.jpg; take the original.
        src = re.sub(r"-\d{2,4}x\d{2,4}(?=\.(?:jpe?g|png|webp)$)", "", src, flags=re.I)
        name = re.sub(r"[-_]+", " ", src.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        text = strip_html(html.unescape(text or ""))
        if text.lower() == name.lower():
            text = ""
        for f in found:
            if f["url"] == src:
                if text and text not in f["alt"]:
                    f["alt"] = f"{text} | {f['alt']}"
                return
        found.append({"url": src, "alt": f"{text} | {name}".strip(" |"), "page": url,
                      "context": _meta(page, "og:title"),
                      "credit": f"Image: {site}"})

    og = _meta(page, "og:image")
    if og:
        # Not og:title: a headline about the S27 often sits on a photo of the S26.
        add(og, _meta(page, "og:image:alt"))
    for fig in re.findall(r"(?is)<figure\b.*?</figure>", body):
        img = re.search(r"(?is)<img\b[^>]*>", fig)
        if not img:
            continue
        src = re.search(r'(?:data-src|src)=["\']([^"\']+)', img.group(0))
        alt = re.search(r'alt=["\']([^"\']*)', img.group(0))
        cap = re.search(r"(?is)<figcaption[^>]*>(.*?)</figcaption>", fig)
        if src:
            add(src.group(1), " ".join(x for x in ((alt.group(1) if alt else ""), cap.group(1) if cap else "") if x))
    for tag in re.findall(r"(?is)<img\b[^>]*>", body):
        src = re.search(r'(?:data-src|src)=["\']([^"\']+)', tag)
        alt = re.search(r'alt=["\']([^"\']*)', tag)
        if src:
            add(src.group(1), alt.group(1) if alt else "")
    # Clips the article hosts itself (a <video> file, og:video, VideoObject).
    # YouTube and X embeds belong to other people and are left alone.
    clips = re.findall(r'(?is)<(?:video|source)\b[^>]*?\bsrc=["\']([^"\']+\.(?:mp4|webm)(?:\?[^"\']*)?)', body)
    clips += [_meta(page, "og:video:secure_url"), _meta(page, "og:video")]
    clips += re.findall(r'"contentUrl"\s*:\s*"([^"]+\.mp4[^"]*)"', page)
    video_title = _meta(page, "og:video:title") or ""
    for src in clips:
        if not src or not re.search(r"\.(mp4|webm)(\?|$)", src.lower()):
            continue
        src = urljoin(url, html.unescape(src))
        if any(f["url"] == src for f in found):
            continue
        name = re.sub(r"[-_]+", " ", urlparse(src).path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        found.append({"url": src, "alt": f"{video_title} | {name}".strip(" |"), "page": url,
                      "context": _meta(page, "og:title"), "credit": f"Video: {site}", "video": True})
    return found[:limit + 3]


def fetch_article(url: str, max_chars: int = 9000) -> dict:
    """Readable text of one article plus any links it makes to manufacturer
    press pages (where real product images live)."""
    try:
        page = _get(url).text
    except requests.HTTPError as e:
        # Some sites (AppleInsider, Android Authority) 403 GitHub's runner IPs.
        if e.response is None or e.response.status_code not in (401, 403, 429):
            raise
        page = _get_via_reader(url)
    body = page
    m = re.search(r"(?is)<article\b.*?</article>", page)
    if m:
        body = m.group(0)
    links = {urljoin(url, h) for h in re.findall(r'href=["\']([^"\'#]+)', body)}
    return {
        "url": url,
        "title": _meta(page, "og:title") or "",
        "text": strip_html(body)[:max_chars],
        "official_links": sorted(l for l in links if is_official(l))[:8],
        "images": article_images(page, body, url),
    }


def press_images(page_url: str, limit: int = 6) -> list[str]:
    """Large images on an official press page: og:image first, then <img>
    sources that look like product shots rather than icons."""
    try:
        page = _get(page_url).text
    except Exception as e:  # noqa: BLE001
        print(f"[news] press page {page_url} skipped: {e}")
        return []
    found = []
    og = _meta(page, "og:image")
    if og:
        found.append(urljoin(page_url, og))
    for src in re.findall(r'<img[^>]+(?:data-src|src)=["\']([^"\']+)', page, re.I):
        low = src.lower()
        if any(bad in low for bad in ("logo", "icon", "sprite", "avatar", ".svg", "1x1", "pixel")):
            continue
        if re.search(r"\.(jpe?g|png|webp)(\?|$)", low):
            found.append(urljoin(page_url, src))
    out = []
    for u in found:
        if u not in out:
            out.append(u)
    return out[:limit]


def fetch_sources(urls: list[str], pause: float = 0.5) -> list[dict]:
    articles = []
    for url in urls:
        try:
            art = fetch_article(url)
            if len(art["text"]) > 400:
                articles.append(art)
        except Exception as e:  # noqa: BLE001
            print(f"[news] article {url} skipped: {type(e).__name__}: {e}")
        time.sleep(pause)
    return articles


# ----------------------------------------------------- site photo libraries ---

# WordPress tech sites whose media libraries answer /wp-json/wp/v2/media?search=
# (checked 2026-12; others refuse or are not WordPress: gizmochina, sammobile, notebookcheck and
# digitaltrends answer 403, xda-developers, androidpolice, macrumors and slashgear 404). Each holds hundreds of
# hands-on photos, official renders and leaks, titled with the model name.
MEDIA_LIBRARIES = ("9to5google.com", "www.androidheadlines.com", "wccftech.com", "9to5mac.com",
                   "www.macworld.com", "www.yankodesign.com",
                   # case leaks and dummy-unit photos of unreleased iPhones (checked live 2026-12-16)
                   "www.idownloadblog.com",
                   # cameras
                   "www.fujirumors.com", "nikonrumors.com", "www.sonyalpharumors.com", "www.canonrumors.com")


def wp_media(site: str, search: str, per_page: int = 100) -> list[dict]:
    """Images and clips in one site's media library whose search matches."""
    try:
        r = requests.get(f"https://{site}/wp-json/wp/v2/media", headers={"User-Agent": USER_AGENT},
                         params={"search": search, "per_page": per_page,
                                 "_fields": "source_url,title,alt_text,caption,mime_type,media_details,link"},
                         timeout=25)
        r.raise_for_status()
        rows = r.json()
    except (requests.RequestException, ValueError) as e:
        print(f"[news] {site} media search failed: {type(e).__name__}")
        return []
    out = []
    for row in rows if isinstance(rows, list) else []:
        mime = row.get("mime_type", "")
        if mime not in ("image/jpeg", "image/png", "image/webp", "video/mp4"):
            continue
        details = row.get("media_details") or {}
        if mime.startswith("image/") and (details.get("width") or 0) < 900:
            continue
        url = row.get("source_url", "")
        # Originals run to 6000 px / 8 MB: take the smallest copy >= 1600 px wide.
        sizes = [v for v in (details.get("sizes") or {}).values()
                 if isinstance(v, dict) and (v.get("width") or 0) >= 1600 and v.get("source_url")]
        if sizes:
            url = min(sizes, key=lambda v: v["width"])["source_url"]
        title = html.unescape(((row.get("title") or {}).get("rendered")) or "")
        caption = strip_html(((row.get("caption") or {}).get("rendered")) or "")
        out.append({
            "url": url,
            "alt": " | ".join(x for x in (title, row.get("alt_text", ""), caption, row.get("source_url", "")) if x),
            "page": row.get("link", ""),
            "credit": f"Image: {site.removeprefix('www.')}",
            "video": mime == "video/mp4",
        })
    return out
