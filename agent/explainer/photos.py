"""Real photos for the photo beats: Commons first, then Openverse; reusable licences only; a batched
Gemini look at the candidates (several pictures per call); a motion graphic where nothing fits.

Runs in the GitHub step (explainer-script.yml) because only GitHub has the Gemini keys. It writes
the chosen URL and credit into the EDL; the Air only downloads them (assets.py).
"""
import os
import re

from ..longform import media, vision
from . import schema

PER_BEAT = 3
BATCH = 24
MAX_VISION_CALLS = 4
PREFERRED_WIDTH = 1200

VISION_PROMPT = """These are {n} pictures for a video about tech history, in order (picture 0 first).
Each one was found by searching for the subject named under it:
{subjects}
For EACH picture return JSON, a list of
{{"id": 0, "match": true, "quality": 4, "shows": "what is visible, under 12 words"}}
match = true only when the picture clearly shows that specific subject (the named person, product, building,
place or event), large enough to recognise. Say false for a different person or product, a generic stock
picture, a diagram or screenshot full of text, a collage, or a picture where the subject is a tiny part.
quality = 1-5 for how good it would look full-screen in a video: sharp, well lit, uncluttered, no watermark."""


def license_label(raw: str) -> str | None:
    """A normalised label when the licence allows reuse with credit (PD, CC0, CC BY, CC BY-SA), else None."""
    s = re.sub(r"\s+", " ", (raw or "").strip().lower().replace("_", " "))
    if not s or re.search(r"\bnc\b|non-?commercial|\bnd\b|no.?deriv|gfdl|fair use|all rights", s):
        return None
    if s.startswith(("public domain", "pd")) or "public domain" in s or s in ("pdm", "pdm 1.0"):
        return "Public domain"
    if s.startswith(("cc0", "cc 0", "cc-0")):
        return "CC0"
    m = re.match(r"^(?:cc )?by(-sa)?(?: (\d\.\d))?(?: [a-z]{2})?$", s.replace("cc-by", "cc by").replace("-sa-", "-sa "))
    if m:
        return f"CC BY{'-SA' if m.group(1) else ''}{' ' + m.group(2) if m.group(2) else ''}"
    return None


def candidates(query: str, used: set, limit: int = PER_BEAT) -> list[dict]:
    """Licensed, large-enough, not-yet-used photos for a query, Commons first then Openverse, wide ones first."""
    ladder = [query]
    words = query.split()
    if len(words) > 3:
        ladder.append(" ".join(words[:3]))
    found = []
    for q in ladder:
        for source in (media.commons_search, media.openverse_search):
            for c in source(q, limit=6):
                lic = license_label(c.get("license", ""))
                if not lic or c["url"] in used or any(c["url"] == f["url"] for f in found):
                    continue
                found.append({"url": c["url"], "title": c.get("title") or "photo", "author": c.get("author") or "Unknown",
                              "license": lic, "page": c.get("page", ""), "width": c.get("width", 0)})
        if len(found) >= limit:
            break
    found.sort(key=lambda c: (c["width"] < PREFERRED_WIDTH,))
    return found[:limit]


def credit_line(c: dict) -> str:
    return f'"{c["title"]}" by {c["author"]}, {c["license"]}, {c["page"]}'


def _vision_check(budget, picks: list[tuple[int, dict]], workdir: str, queries: dict) -> dict[int, list[dict]]:
    """Verdicts keyed by beat index, one list entry per candidate in picks order. Empty dict = not checked."""
    thumbs, owners = [], []
    for bi, cand in picks:
        path = media._download(cand["url"], os.path.join(workdir, f"cand_{len(thumbs)}.jpg"))
        t = vision.thumb(path) if path else None
        if t:
            thumbs.append(t)
            owners.append((bi, cand))
    verdicts: dict[int, list] = {}
    for start in range(0, len(thumbs), BATCH):
        chunk, own = thumbs[start:start + BATCH], owners[start:start + BATCH]
        subjects = "\n".join(f"picture {n}: {queries[bi]}" for n, (bi, _) in enumerate(own))
        try:
            out = budget.generate("vision", VISION_PROMPT.format(n=len(chunk), subjects=subjects), want_json=True,
                                  temperature=0.1, images=chunk, timeout=300)
        except Exception as e:  # noqa: BLE001 - no check is better than no video
            print(f"[photos] vision check stopped: {str(e)[:160]}")
            break
        if isinstance(out, dict):
            out = next((v for v in out.values() if isinstance(v, list)), [])
        by_id = {v.get("id"): v for v in out if isinstance(v, dict)}
        for n, (bi, cand) in enumerate(own):
            verdicts.setdefault(bi, []).append((cand, by_id.get(n, {})))
    return verdicts


def resolve(edl: dict, budget, workdir: str) -> list[str]:
    """Fills every photo beat with a picked photo (asset, url, credit) or a motion graphic. Returns a log."""
    os.makedirs(workdir, exist_ok=True)
    flat = schema.beats(edl)
    photo_idx = [i for i, b in enumerate(flat) if b["visual"].get("type") == "photo"]
    per_beat = PER_BEAT if len(photo_idx) * PER_BEAT <= BATCH * MAX_VISION_CALLS else 2
    used, cands, log = set(), {}, []
    for i in photo_idx:
        cands[i] = candidates(flat[i]["visual"]["query"], used, per_beat)
        used.update(c["url"] for c in cands[i][:1])
    queries = {i: flat[i]["visual"]["query"] for i in photo_idx}
    verdicts = {}
    if budget is not None:
        verdicts = _vision_check(budget, [(i, c) for i in photo_idx for c in cands[i]], workdir, queries)
        if not verdicts and any(cands.values()):
            log.append("photo check skipped: first licensed candidate used for every beat")
    taken = set()
    for i in photo_idx:
        v = flat[i]["visual"]
        pool = cands[i]
        if verdicts and i in verdicts:
            ok = [(c, j) for c, j in verdicts[i] if j.get("match") is True]
            ok.sort(key=lambda cj: -int(cj[1].get("quality") or 0))
            pool = [c for c, _ in ok]
        elif verdicts and pool:
            log.append(f"beat {i}: {v['query']!r} could not be checked (thumbnails refused); first licensed candidate used")
        pick = next((c for c in pool if c["url"] not in taken), None)
        if pick is None:
            before = flat[i - 1]["visual"] if i else None
            after = flat[i + 1]["visual"] if i + 1 < len(flat) else None
            flat[i]["visual"] = schema.fallback_visual(flat[i]["say"], before, after)
            log.append(f"beat {i}: no usable photo for {v['query']!r}; used {flat[i]['visual']['kind']}")
            continue
        taken.add(pick["url"])
        v.update(asset=f"photo_{i:02d}", url=pick["url"],
                 credit={k: pick[k] for k in ("title", "author", "license", "page")})
    return log
