"""
Turns a script's visual plan into files on disk.

  product  real photos: manufacturer press pages linked from the source
           articles, then Wikimedia Commons (freely licensed, credited)
  concept  AI renders of rumored products, labelled CONCEPT on screen:
           Cloudflare Workers AI FLUX (free daily allowance, needs an account);
           Pollinations only with LONGFORM_POLLINATIONS=1 (low quality)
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
import subprocess
import time
from urllib.parse import quote, urlparse

import requests
from PIL import Image

from .. import config
from . import match, news, usage, vision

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
            "title": (row.get("title") or "").strip(), "author": creator, "width": row.get("width") or 0,
            "license": f"{str(row.get('license', '')).upper()} {row.get('license_version', '')}".strip(),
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
            "title": re.sub(r"^File:", "", page.get("title", "")), "author": artist[:60],
            "width": info.get("width") or 0, "license": license_name,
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
                self._images.append({"url": url, "credit": f"Press image: {host}", "page": link,
                                     "alt": f"{link} {url}"})

    def matching(self, name: str) -> list[dict]:
        """Press images whose page or file name names exactly this model."""
        if self._images is None:
            self._load()
        return [im for im in self._images if match.matches(name, im["alt"])]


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
    engines = [("Cloudflare FLUX", _cloudflare)]
    if os.getenv("LONGFORM_POLLINATIONS") == "1":
        # Off by default: its free model gives soft, smeary phones that look
        # worse on screen than an honest name card.
        engines.append(("Pollinations", _pollinations))
    for name, fn in engines:
        got = fn(full, path)
        if got:
            return {"type": "image", "path": got, "credit": f"AI concept render ({name})",
                    "label": "CONCEPT RENDER"}
    return None


# ------------------------------------------------------------------ stock ---

_stock_used: set = set()


def stock_clip(query: str, path: str) -> dict | None:
    """First landscape Pexels clip for the query that this run has not shown yet
    (similar queries return the same top clip, which made one clip fill a video)."""
    key = config.PEXELS_API_KEY
    if not key:
        return None
    if match.is_device_query(query):
        print(f"[media] not searching stock footage for {query!r}: it would show someone else's device")
        return None
    try:
        usage.take("pexels")
    except usage.CapReached as e:
        print(f"[media] {e}")
        return None
    try:
        r = requests.get(PEXELS_VIDEOS, headers={"Authorization": key}, timeout=30,
                         params={"query": query, "orientation": "landscape", "per_page": 15})
        r.raise_for_status()
        videos = r.json().get("videos", [])
    except (requests.RequestException, ValueError) as e:
        print(f"[media] Pexels failed for {query!r}: {e}")
        return None
    fresh = [v for v in videos if v.get("id") not in _stock_used]
    for v in fresh or videos:        # every result already shown: a repeat beats an empty shot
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
        _stock_used.add(v.get("id"))
        return {"type": "video", "path": path,
                "credit": f"Pexels: {v.get('user', {}).get('name', 'Pexels')}"}
    return None


# ---------------------------------------------------------------- resolve ---

MAX_CONCEPTS = int(os.getenv("LONGFORM_MAX_CONCEPTS", "5"))
# Different pictures kept per product; the renderer cuts between them.
POOL_SIZE = int(os.getenv("LONGFORM_POOL", "14"))
MAX_VIDEO_BYTES = 80 * 1024 * 1024
# Times one picture/clip may lead a visual before the video switches to other footage.
MAX_REPEATS = int(os.getenv("LONGFORM_MAX_REPEATS", "2"))
GENERIC_STOCK = "abstract light streaks"      # b-roll for a stock visual without a query; no device in it
BRANDS = {"samsung", "apple", "google", "sony", "nikon", "canon", "fujifilm", "fuji", "oneplus",
          "xiaomi", "nothing", "motorola", "huawei", "oppo", "vivo", "asus", "microsoft"}
# Library uploads that carry the model name but are not the device itself.
NOT_THE_DEVICE = ("case", "cases", "cover", "wallpaper", "wallpapers", "screenshot", "deal", "deals",
                  "logo", "chart", "graph", "box", "packaging", "charger", "cable", "strap", "sale",
                  "price", "coupon", "featured image", "header", "banner", "icon", "app", "settings",
                  "protector", "vs", "leaderboard", "benchmark", "geekbench", "certification", "3c",
                  "tenaa", "fcc", "listing", "database", "weibo", "tweet", "post", "ui", "one ui",
                  "teardown", "internals", "vapor", "battery", "comparison", "infographic", "table",
                  "spec sheet", "specs", "survey", "poll", "render vs", "mount")

# On a leaked picture these are not signs of a wrong upload: leakers post dummies next to last year's phone, case
# leaks show the cut-outs, and a leak is often a Weibo post.
LEAK_SOFT = ("case", "cases", "cover", "weibo", "tweet", "post", "vs", "render vs", "comparison", "mount")
# Searches added for a rumored model: uploads titled "<model> leak" rarely say anything else.
LEAK_TERMS = ("leak", "render", "dummy", "CAD")

_library_cache: dict[str, list[dict]] = {}


def _search_text(name: str) -> str:
    words = name.split()
    while len(words) > 2 and words[0].lower() in BRANDS:
        words = words[1:]
    return " ".join(words)


def _is_device_shot(name: str, alt: str, leak: bool = False) -> bool:
    low, own = alt.lower(), name.lower()
    soft = LEAK_SOFT if leak and match.has_leak_words(alt) else ()
    return not any(re.search(rf"\b{re.escape(w)}\b", low) and w not in own and w not in soft
                   for w in NOT_THE_DEVICE)


def library(name: str, leak: bool = False) -> list[dict]:
    """Photos (and the odd clip) of exactly `name` from tech sites' media
    libraries, alternating between sites so consecutive cuts look different.
    For a rumored model (`leak`) the sites are also searched for "<model>
    leak / render / dummy / CAD", leak pictures come first, and the caption
    filter lets case leaks and dummy comparisons through."""
    if not match.has_model(name):
        return []
    key = " ".join(sorted(match.model_tokens(name))) + (":leak" if leak else "")
    if key in _library_cache:
        return _library_cache[key]
    base = _search_text(name)
    terms = [base] + ([f"{base} {w}" for w in LEAK_TERMS] if leak else [])
    per_site: dict[str, list[dict]] = {}
    seen: set[str] = set()
    capped = False
    for term in terms:
        for site in news.MEDIA_LIBRARIES:
            try:
                usage.take("media_library")
            except usage.CapReached as e:
                print(f"[media] {e}")
                capped = True
                break
            rows = [r for r in news.wp_media(site, term)
                    if r["url"] not in seen and match.matches(name, r["alt"]) and _is_device_shot(name, r["alt"], leak)]
            seen.update(r["url"] for r in rows)
            per_site.setdefault(site, []).extend(rows)
        if capped or sum(len(r) for r in per_site.values()) >= POOL_SIZE + 4:
            break
    sites = list(per_site.values())
    if leak:
        sites = [sorted(rows, key=lambda r: not match.has_leak_words(r["alt"])) for rows in sites]
    out = []
    for i in range(max((len(r) for r in sites), default=0)):
        for rows in sites:
            if i < len(rows):
                out.append(rows[i])
    _library_cache[key] = out
    return out


def _download_video(url: str, path: str) -> str | None:
    if url in _url_failed:
        return None
    try:
        with requests.get(url, headers={"User-Agent": news.USER_AGENT}, stream=True, timeout=60) as r:
            r.raise_for_status()
            size = 0
            with open(path, "wb") as fh:
                for chunk in r.iter_content(1 << 16):
                    size += len(chunk)
                    if size > MAX_VIDEO_BYTES:
                        raise ValueError("clip too large")
                    fh.write(chunk)
        return path
    except (requests.RequestException, ValueError) as e:
        _url_failed.add(url)
        print(f"[media] clip {url[:80]} skipped: {e}")
        return None


def _video_thumb(path: str) -> str | None:
    out = path + ".jpg"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", path, "-frames:v", "1", out],
                       check=True, timeout=60)
        return out
    except (subprocess.SubprocessError, OSError):
        return None


def _model_key(name: str) -> str:
    return " ".join(sorted(match.model_tokens(name)))


class _Pools:
    """Per product: many different pictures of exactly that model, checked by
    one Gemini vision call for the whole video."""

    def __init__(self, script: dict, workdir: str):
        self.images = script.get("images") or []
        self.press = PressPool(script.get("official_links", []))
        self.workdir = workdir
        self.pools: dict[str, list[dict]] = {}
        self.n = 0
        self.renders = 0

    key = staticmethod(_model_key)

    def _fetch(self, hit: dict) -> dict | None:
        self.n += 1
        if hit.get("video"):
            path = _download_video(hit["url"], os.path.join(self.workdir, f"clip_{self.n}.mp4"))
            return {"type": "video", "path": path, "credit": hit["credit"], "url": hit["url"],
                    "source_page": hit.get("page", ""), "alt": hit.get("alt", "")} if path else None
        path = _download(hit["url"], os.path.join(self.workdir, f"img_{self.n}.jpg"))
        if not path:
            return None
        with Image.open(path) as im:
            if im.width < MIN_IMAGE_WIDTH:
                return None
        diagram = str(hit.get("seen", "")).startswith(("cad", "chart")) or re.search(
            r"\b(cad|diagram|illustration|dimensions?|schematic|drawing)\b", hit.get("alt", ""), re.I)
        return {"type": "image", "path": path, "credit": hit["credit"], "source_page": hit.get("page", ""),
                "alt": hit.get("alt", ""), "url": hit["url"], "whole": bool(diagram)}

    def candidates(self, name: str, chosen: int | None = None, leak: bool = False) -> list[dict]:
        """Pictures to try for `name`, best first: the one the script chose, every article picture of that
        model (for a rumored one also leak renders whose caption lacks the model number), press images, then
        the media libraries (searched for leak pictures too when `leak`) and the open-licence archives."""
        cands = []
        if isinstance(chosen, int) and 0 <= chosen < len(self.images):
            cands.append(self.images[chosen])
        cands += [im for im in self.images
                  if match.matches(name, im["alt"] + " " + im["url"], im.get("context", ""))
                  or (leak and match.leak_shot(name, im["alt"], im["url"], im.get("context", "")))]
        cands += self.press.matching(name)
        cands += library(name, leak)
        if len(cands) < 4:
            cands += [h for h in openverse_search(name) + commons_search(name)
                      if match.matches(name, h.get("title", "") + " " + h["url"])]
        return cands

    def gather(self, names: dict[str, int | None], rumored: frozenset = frozenset()) -> None:
        """names: product name -> the article image the script chose for it.
        rumored: model keys (see key()) whose leak pictures are searched for."""
        fetched: dict[str, list[dict]] = {}
        for name, chosen in names.items():
            k = self.key(name)
            if k in fetched or not match.has_model(name):
                continue
            cands = self.candidates(name, chosen, k in rumored)
            got, urls = [], set()
            for hit in cands:
                if len(got) >= POOL_SIZE + 4:
                    break
                # The same upload at several sizes (a 400 px thumbnail of the 2500 px render) is one picture.
                ident = _upload_id(hit["url"])
                if hit["url"] in urls or ident in urls:
                    continue
                urls.update((hit["url"], ident))
                asset = self._fetch(hit)
                if asset:
                    got.append(asset)
            fetched[k] = got
            print(f"[media] {name}: {len(got)} pictures/clips")
        # One vision call for every picture in the video.
        flat = [(k, a) for k, assets in fetched.items() for a in assets]
        thumbs, idx = [], []
        for n, (k, a) in enumerate(flat[:80]):
            src = a["path"] if a["type"] == "image" else _video_thumb(a["path"])
            b = vision.thumb(src) if src else None
            if b:
                thumbs.append(b)
                idx.append(n)
        verdicts = vision.check_many(thumbs, [next(nm for nm in names if self.key(nm) == flat[n][0])
                                               for n in idx]) if thumbs else None
        dropped = set()
        if verdicts is not None:
            for n, v in zip(idx, verdicts):
                if not vision.keep(v):
                    dropped.add(n)
                elif v and str(v.get("kind", "")).startswith(("cad",)):
                    flat[n][1]["whole"] = True
        for n, (k, a) in enumerate(flat):
            if n not in dropped:
                self.pools.setdefault(k, [])
                if len(self.pools[k]) < POOL_SIZE:
                    self.pools[k].append(a)
        if dropped:
            print(f"[media] vision check dropped {len(dropped)} pictures that were not the device")

    def pool(self, name: str) -> list[dict]:
        return self.pools.get(self.key(name), []) if match.has_model(name) else []

    def render(self, name: str, prompt: str) -> dict | None:
        if self.renders >= MAX_CONCEPTS:
            return None
        self.renders += 1
        self.n += 1
        asset = concept_render(prompt or f"{name} concept, studio product render",
                               os.path.join(self.workdir, f"ai_{self.n}.jpg"))
        if asset:
            self.pools.setdefault(self.key(name), []).append(asset)
        return asset


def _upload_id(url: str) -> str:
    name = url.split("?")[0].rsplit("/", 1)[-1].lower()
    return name if len(name) >= 15 else url


def _visual_name(v: dict) -> str:
    return str(v.get("product") or (v.get("query") if v.get("kind") != "stock" else "") or "")


def auto_cut(script: dict) -> int:
    """Adds a visual wherever the narration names a product that is not
    already on screen, so the picture follows the words sentence by sentence.
    Returns how many were added."""
    kinds: dict[str, str] = {}
    for ch in script["chapters"]:
        for v in ch["visuals"]:
            if v.get("kind") in ("product", "concept") and match.has_model(_visual_name(v)):
                kinds.setdefault(_visual_name(v), v["kind"])
    if script.get("product") and match.has_model(script["product"]):
        kinds.setdefault(script["product"], "concept")
    added = 0
    for ch in script["chapters"]:
        text = ch.get("narration") or ""
        anchored = []
        for v in ch["visuals"]:
            at = match.phrase_index(v.get("say") or "", text)
            anchored.append((at, v))
        for start, sentence in match.sentences(text):
            end = start + len(sentence)
            for name, kind in kinds.items():
                if not match.mentioned(name, sentence):
                    continue
                shown = any(start <= at < end and _visual_name(v) and
                            match.model_tokens(_visual_name(v)) == match.model_tokens(name)
                            for at, v in anchored)
                if shown:
                    continue
                say = " ".join(sentence.split()[:6])
                v = {"kind": kind, "product": name, "say": say, "auto": True}
                anchored.append((match.phrase_index(say, text), v))
                added += 1
                break  # one new cut per sentence
        order = {id(v): n for n, (_, v) in enumerate(anchored)}
        anchored.sort(key=lambda p: (p[0] if p[0] >= 0 else 10 ** 9, order[id(p[1])]))
        ch["visuals"] = [v for _, v in anchored]
    main = script.get("product")
    if (main and match.has_model(main) and script["chapters"]
            and not any(match.same_model(_visual_name(v), main) for ch in script["chapters"] for v in ch["visuals"])):
        # The video's own product is on screen at least once even if the narration never names it.
        first = script["chapters"][0]
        say = " ".join((first.get("narration") or "").split()[:6])
        first["visuals"].insert(0, {"kind": kinds[main], "product": main, "say": say, "auto": True})
        added += 1
    return added


def drop_device_stock(script: dict) -> int:
    """Stock footage of phones, tablets, laptops and the like is some other product: each such visual
    becomes a visual of the video's own product when the chapter talks about it (always, in a rumor video) or
    is removed. Returns how many were changed."""
    main, rumor, changed = str(script.get("product") or ""), match.rumored(script), 0
    chapters = script["chapters"]
    for n, ch in enumerate(chapters):
        text = ch.get("narration") or ""
        prev = chapters[n - 1].get("narration") or "" if n else ""
        kept = []
        for v in ch["visuals"]:
            if v.get("kind") == "stock" and match.is_device_query(str(v.get("query", ""))):
                changed += 1
                v = match.swap_device_stock(v, main, rumor, text, prev)
                if v is None:
                    continue
            kept.append(v)
        ch["visuals"] = kept
    return changed


def resolve(script: dict, workdir: str) -> list[dict]:
    """Sets v['assets'] (many different pictures/clips of exactly the product
    named) and v['asset'] (the first) on every product/concept/stock visual,
    and returns the credits list. Nothing is ever shown in place of a
    different product: a model with no picture gets a name card."""
    swapped = drop_device_stock(script)
    if swapped:
        print(f"[media] {swapped} stock visuals would have shown someone else's device; replaced or removed")
    added = auto_cut(script)
    if added:
        print(f"[media] added {added} cuts where the narration names a product")
    pools = _Pools(script, workdir)
    wanted: dict[str, int | None] = {}
    rumored = set()
    main = script.get("product") or ""
    if main and match.has_model(main):
        wanted[main] = None          # its pool is gathered even if no visual names it
        if match.rumored(script):
            rumored.add(_model_key(main))
    for ch in script["chapters"]:
        for v in ch["visuals"]:
            if v.get("kind") in ("product", "concept", "callouts"):
                name = _visual_name(v)
                if wanted.get(name) is None:
                    wanted[name] = v.get("image")
                if v["kind"] == "concept":
                    rumored.add(_model_key(name))
    pools.gather(wanted, frozenset(rumored))
    credits = []
    shown: dict[str, int] = {}      # asset path -> times it led a visual
    for c, ch in enumerate(script["chapters"]):
        for i, v in enumerate(ch["visuals"]):
            kind = v.get("kind")
            if kind not in ("product", "concept", "stock", "callouts"):
                continue
            name = _visual_name(v)
            exhausted = False
            if kind == "stock":
                query = str(v.get("query") or GENERIC_STOCK)
                clip = None if match.is_device_query(query) else stock_clip(query, os.path.join(workdir, f"stock_{c}_{i}.mp4"))
                assets = [clip] if clip else []
            else:
                assets = pools.pool(name)
                if not assets and kind == "concept":
                    r = pools.render(name, v.get("prompt"))
                    assets = [r] if r else []
                    v["is_render"] = bool(r)
                elif isinstance(v.get("image"), int) and 0 <= v["image"] < len(script.get("images") or []):
                    # The picture the script picked for this moment goes first.
                    url = script["images"][v["image"]]["url"]
                    assets = sorted(assets, key=lambda a: a.get("url") != url)
                assets = sorted(assets, key=lambda a: shown.get(a["path"], 0))   # stable: least shown first
                if kind in ("product", "concept") and assets and shown.get(assets[0]["path"], 0) >= MAX_REPEATS:
                    # Every picture of the product has led enough cuts: never b-roll (a stock search for a product
                    # name finds other products); a cut added automatically goes, a chosen one becomes a name card.
                    exhausted = True
                    assets = []
            if exhausted and v.get("auto"):
                v["asset"] = None
                continue
            if not assets:
                if kind in ("stock", "callouts"):
                    v["asset"] = None      # callouts need a real photo; without one the visual is dropped
                    continue
                print(f"[media] no picture of {name!r}; showing a name card instead")
                v["kind"] = "card"
                v["title"] = name or script.get("product", "")
                v["label"] = "RUMORED" if kind == "concept" else (script.get("brand") or "").upper()
                continue
            v["assets"] = assets
            v["asset"] = assets[0]
            shown[assets[0]["path"]] = shown.get(assets[0]["path"], 0) + 1
            for a in assets:
                if a["credit"] not in credits:
                    credits.append(a["credit"])
    for ch in script["chapters"]:
        ch["visuals"] = [v for v in ch["visuals"] if v.get("kind") not in ("product", "concept", "stock", "callouts")
                         or v.get("asset")]
    return credits
