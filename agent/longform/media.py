"""
Turns a script's visual plan into files on disk.

  product  real photos: manufacturer press pages linked from the source
           articles, then Wikimedia Commons (freely licensed, credited)
  concept  AI renders of rumored products, labelled CONCEPT on screen:
           Cloudflare Workers AI FLUX (free daily allowance, needs an account)
           or Pollinations (free, no key, 1 image per ~45 s)
  stock    landscape b-roll from Pexels (free, already used by the Shorts)
  table / stat  drawn by graphics.py, nothing to fetch

Every asset records where it came from so the video description can credit it.
A visual that cannot be fetched degrades to another kind instead of failing
the run.
"""
import base64
import hashlib
import io
import os
import re
import time
from urllib.parse import quote, urlparse

import requests
from PIL import Image

from .. import config
from . import news, usage

# Wikimedia and Flickr ask automated clients for an honest, descriptive user
# agent with a way to reach the operator, and refuse (429 "robot policy")
# clients that pretend to be a browser. MEDIA_CONTACT (a URL or e-mail, set
# as a GitHub variable) is appended when present.
_CONTACT = os.getenv("MEDIA_CONTACT", "").strip()
MEDIA_UA = "TechVideoAgent/1.0 (open-source video generator" + (f"; {_CONTACT}" if _CONTACT else "") + \
    f") python-requests/{requests.__version__}"
UA = {"User-Agent": MEDIA_UA}
# Hosts that get the honest agent, at most one request per HOST_SPACING s,
# and are left alone for the rest of the run after a 429/403.
POLITE_HOSTS = ("wikimedia.org", "staticflickr.com", "flickr.com", "openverse.org")
HOST_SPACING = 1.5
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
POLLINATIONS = "https://image.pollinations.ai/prompt/{prompt}"
CF_FLUX = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell"
PEXELS_VIDEOS = "https://api.pexels.com/videos/search"
MIN_IMAGE_WIDTH = 700
POLLINATIONS_SPACING = 47.0

_last_pollinations = 0.0
_host_last: dict[str, float] = {}
_host_refused: set[str] = set()
_url_failed: set[str] = set()
_commons_cache: dict[str, list[dict]] = {}


def _slug(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:10]


def _save_image(data: bytes, path: str, crop_bottom: float = 0.0) -> str | None:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:  # noqa: BLE001 - not an image (HTML error page etc.)
        return None
    if img.width < MIN_IMAGE_WIDTH:
        return None
    img = img.convert("RGB")
    if crop_bottom:
        img = img.crop((0, 0, img.width, int(img.height * (1 - crop_bottom))))
    img.save(path, "JPEG", quality=92)
    return path


def _download(url: str, path: str, **kw) -> str | None:
    host = urlparse(url).hostname or ""
    polite = host.endswith(POLITE_HOSTS)
    if url in _url_failed or host in _host_refused:
        return None
    if polite:
        wait = _host_last.get(host, 0.0) + HOST_SPACING - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _host_last[host] = time.monotonic()
    try:
        r = requests.get(url, headers={"User-Agent": MEDIA_UA if polite else news.USER_AGENT}, timeout=60)
        r.raise_for_status()
    except requests.RequestException as e:
        _url_failed.add(url)
        status = getattr(getattr(e, "response", None), "status_code", None)
        if polite and status in (403, 429):
            _host_refused.add(host)
            print(f"[media] {host} refused ({status}); not asking it again this run")
        else:
            print(f"[media] download failed {url[:90]}: {e}")
        return None
    return _save_image(r.content, path, **kw)


# ---------------------------------------------------------------- product ---

def _commons_thumb(url: str, width: int = 1280) -> str:
    """upload.wikimedia.org original -> its 1280px thumbnail (originals of
    phone photos run to 13,000 px and 20 MB)."""
    if "upload.wikimedia.org" in url:
        url = url.split("?")[0]
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w)/(\w\w)/([^/?#]+)$", url)
    if not m or url.lower().endswith((".svg", ".tif", ".tiff")):
        return url
    base, a, ab, name = m.groups()
    return f"{base}/thumb/{a}/{ab}/{name}/{width}px-{name}"


_openverse_token: str | None = None


def _openverse_headers() -> dict:
    """Anonymous Openverse use is throttled per IP, and GitHub runners share
    IPs. A free registered app (OPENVERSE_CLIENT_ID / OPENVERSE_CLIENT_SECRET,
    see https://api.openverse.org/v1/#tag/auth) gets its own allowance."""
    global _openverse_token
    cid, secret = os.getenv("OPENVERSE_CLIENT_ID"), os.getenv("OPENVERSE_CLIENT_SECRET")
    if _openverse_token is None and cid and secret:
        try:
            r = requests.post(OPENVERSE_API.replace("images/", "auth_tokens/token/"), headers=UA, timeout=30,
                              data={"grant_type": "client_credentials", "client_id": cid, "client_secret": secret})
            r.raise_for_status()
            _openverse_token = r.json()["access_token"]
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"[media] Openverse sign-in failed, searching anonymously: {type(e).__name__}")
            _openverse_token = ""
    if _openverse_token:
        return {**UA, "Authorization": f"Bearer {_openverse_token}"}
    return UA


def openverse_search(query: str, limit: int = 6) -> list[dict]:
    """Openverse indexes Wikimedia Commons, Flickr and other openly licensed
    sources; only licences that allow commercial use and modification."""
    key = f"ov:{query}"
    if key in _commons_cache:
        return _commons_cache[key]
    try:
        usage.take("openverse")
        r = requests.get(OPENVERSE_API, headers=_openverse_headers(), timeout=30, params={
            "q": query, "license_type": "commercial,modification",
            "page_size": limit * 2, "mature": "false"})
        r.raise_for_status()
        rows = r.json().get("results", [])
    except (requests.RequestException, ValueError, usage.CapReached) as e:
        print(f"[media] Openverse failed for {query!r}: {e}")
        rows = []
    results = []
    for row in rows:
        if (row.get("width") or 0) < MIN_IMAGE_WIDTH or not row.get("url"):
            continue
        creator = (row.get("creator") or "Unknown")[:50]
        results.append({
            # Wikimedia refuses thumbnails wider than the original.
            "url": (_commons_thumb(row["url"]) if (row.get("width") or 0) > 1280
                    else row["url"].split("?")[0]),
            "page": row.get("foreign_landing_url", ""),
            "credit": f"{creator} / {row.get('source', 'Openverse')} "
                      f"(CC {str(row.get('license', '')).upper()} {row.get('license_version', '')})".strip(),
        })
        if len(results) >= limit:
            break
    _commons_cache[key] = results
    return results

def commons_search(query: str, limit: int = 6) -> list[dict]:
    """Freely licensed photos on Wikimedia Commons for `query`."""
    if query in _commons_cache:
        return _commons_cache[query]
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": limit * 2,
        "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280,
    }
    data = {}
    for attempt in range(4):
        try:
            r = requests.get(COMMONS_API, params=params, headers=UA, timeout=30)
            data = r.json()
            if "error" not in data and r.status_code == 200:
                break
        except (requests.RequestException, ValueError):
            pass
        time.sleep(3 * (attempt + 1))
    results = []
    for page in sorted((data.get("query") or {}).get("pages", {}).values(),
                       key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if (info.get("width") or 0) < MIN_IMAGE_WIDTH:
            continue
        meta = info.get("extmetadata") or {}
        artist = news.strip_html((meta.get("Artist") or {}).get("value", "")) or "Unknown"
        license_name = (meta.get("LicenseShortName") or {}).get("value", "")
        results.append({
            "url": info.get("thumburl") or info.get("url"),
            "page": info.get("descriptionurl", ""),
            "credit": f"{artist[:60]} / Wikimedia Commons ({license_name})".strip(),
        })
        if len(results) >= limit:
            break
    _commons_cache[query] = results
    return results


class PressPool:
    """Images from manufacturer press pages the source articles linked to."""

    def __init__(self, official_links: list[str]):
        self._links = list(official_links)
        self._images: list[dict] | None = None
        self._next = 0

    def _load(self):
        self._images = []
        for link in self._links[:6]:
            host = link.split("/")[2] if "//" in link else link
            for url in news.press_images(link):
                self._images.append({"url": url, "credit": f"Press image: {host}", "page": link})

    def take(self) -> dict | None:
        if self._images is None:
            self._load()
        if self._next >= len(self._images):
            return None
        self._next += 1
        return self._images[self._next - 1]


# ---------------------------------------------------------------- concept ---

def _cloudflare(prompt: str, path: str) -> str | None:
    account, token = os.getenv("CLOUDFLARE_ACCOUNT_ID"), os.getenv("CLOUDFLARE_API_TOKEN")
    if not (account and token):
        return None
    try:
        usage.take("cloudflare_image")
    except usage.CapReached as e:
        print(f"[media] {e}")
        return None
    try:
        r = requests.post(CF_FLUX.format(account=account),
                          headers={"Authorization": f"Bearer {token}"},
                          json={"prompt": prompt, "steps": 6}, timeout=120)
        r.raise_for_status()
        image = (r.json().get("result") or {}).get("image")
    except (requests.RequestException, ValueError) as e:
        print(f"[media] Cloudflare FLUX failed: {e}")
        return None
    return _save_image(base64.b64decode(image), path) if image else None


def _pollinations(prompt: str, path: str) -> str | None:
    global _last_pollinations
    url = POLLINATIONS.format(prompt=quote(prompt[:400])) + \
        f"?width=1920&height=1080&nologo=true&seed={int(_slug(prompt), 16) % 100000}"
    for attempt in range(3):
        wait = POLLINATIONS_SPACING - (time.time() - _last_pollinations)
        if wait > 0:
            time.sleep(wait)
        _last_pollinations = time.time()
        try:
            usage.take("pollinations")
        except usage.CapReached as e:
            print(f"[media] {e}")
            return None
        try:
            r = requests.get(url, headers=UA, timeout=150)
        except requests.RequestException as e:
            print(f"[media] Pollinations error: {e}")
            continue
        if r.status_code == 200:
            # The free tier stamps a small logo bottom-right: crop it off.
            return _save_image(r.content, path, crop_bottom=0.07)
        print(f"[media] Pollinations HTTP {r.status_code}: {r.text[:120]}")
    return None


def concept_render(prompt: str, path: str) -> dict | None:
    full = (f"{prompt}. Photorealistic product photography, studio lighting, "
            "dark gradient background, sharp focus, 8k, no text, no watermark")
    for name, fn in (("Cloudflare FLUX", _cloudflare), ("Pollinations", _pollinations)):
        got = fn(full, path)
        if got:
            return {"type": "image", "path": got, "credit": f"AI concept render ({name})",
                    "label": "CONCEPT RENDER"}
    return None


# ------------------------------------------------------------------ stock ---

def stock_clip(query: str, path: str) -> dict | None:
    key = config.PEXELS_API_KEY
    if not key:
        return None
    try:
        usage.take("pexels")
    except usage.CapReached as e:
        print(f"[media] {e}")
        return None
    try:
        r = requests.get(PEXELS_VIDEOS, headers={"Authorization": key}, timeout=30,
                         params={"query": query, "orientation": "landscape", "per_page": 8})
        r.raise_for_status()
        videos = r.json().get("videos", [])
    except (requests.RequestException, ValueError) as e:
        print(f"[media] Pexels failed for {query!r}: {e}")
        return None
    for v in videos:
        files = [f for f in v.get("video_files", []) if (f.get("width") or 0) >= 1280
                 and (f.get("height") or 0) < (f.get("width") or 0)]
        if not files:
            continue
        best = min(files, key=lambda f: abs((f.get("width") or 0) - 1920))
        try:
            with requests.get(best["link"], stream=True, timeout=90) as resp:
                resp.raise_for_status()
                with open(path, "wb") as fh:
                    for chunk in resp.iter_content(1 << 16):
                        fh.write(chunk)
        except requests.RequestException:
            continue
        return {"type": "video", "path": path,
                "credit": f"Pexels: {v.get('user', {}).get('name', 'Pexels')}"}
    return None


# ---------------------------------------------------------------- resolve ---

def _product(query: str, base: str, press: PressPool, used: set[str]) -> dict | None:
    hits = openverse_search(query) or commons_search(query)
    for n, hit in enumerate(hits):
        if hit["url"] in used:
            continue
        path = _download(hit["url"], f"{base}_c{n}.jpg")
        if path:
            used.add(hit["url"])
            return {"type": "image", "path": path, "credit": hit["credit"], "source_page": hit["page"]}
    while True:
        hit = press.take()
        if not hit:
            return None
        if hit["url"] in used:
            continue
        path = _download(hit["url"], f"{base}_p.jpg")
        if path:
            used.add(hit["url"])
            return {"type": "image", "path": path, "credit": hit["credit"], "source_page": hit["page"]}


MAX_CONCEPTS = int(os.getenv("LONGFORM_MAX_CONCEPTS", "5"))


def resolve(script: dict, workdir: str) -> list[dict]:
    """Sets v['asset'] on every image/video visual. Returns the credits list.

    At most MAX_CONCEPTS images are generated per video; later concept
    visuals reuse those renders (with a different camera move), so one video
    never spends more than a handful of the day's free image allowance."""
    press = PressPool(script.get("official_links", []))
    concepts: list[dict] = []
    used: set[str] = set()
    credits = []
    hero_q = script.get("hero_query") or script.get("product", "")
    for c, ch in enumerate(script["chapters"]):
        for i, v in enumerate(ch["visuals"]):
            kind = v.get("kind")
            if kind in ("table", "stat"):
                continue
            base = os.path.join(workdir, f"v{c}_{i}")
            asset = None
            if kind == "product":
                asset = _product(v.get("query", hero_q), base, press, used) \
                    or _product(hero_q, base, press, used)
            if kind == "concept" or (kind == "product" and asset is None):
                if len(concepts) < MAX_CONCEPTS:
                    asset = concept_render(v.get("prompt") or script.get("concept_prompt")
                                           or f"{script.get('product', '')} concept", base + "_ai.jpg")
                    if asset:
                        concepts.append(asset)
                if asset is None and concepts:
                    asset = concepts[(c + i) % len(concepts)]
            if kind == "stock" or asset is None:
                asset = stock_clip(v.get("query") or "technology closeup", base + ".mp4")
            if asset is None:
                asset = _product(hero_q, base, press, used)
            if asset is None:
                print(f"[media] chapter {c} visual {i} ({kind}) has no asset; dropped")
                v["asset"] = None
                continue
            v["asset"] = asset
            if asset["credit"] not in credits:
                credits.append(asset["credit"])
    for ch in script["chapters"]:
        ch["visuals"] = [v for v in ch["visuals"] if v.get("kind") in ("table", "stat") or v.get("asset")]
    return credits
