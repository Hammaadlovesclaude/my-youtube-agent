"""
Renders a researched, narrated, media-resolved script into:

  * the 16:9 long-form video (1920x1080, 30 fps)
  * vertical Shorts cut from its chapters (1080x1920), with big captions
  * a 1280x720 thumbnail

Every frame is produced in Python (Pillow) and piped into ffmpeg, so photos,
stock clips and motion graphics share one code path. Chapters render in
parallel processes and are joined without re-encoding.
"""
import itertools
import math
import os
import random
import re
import subprocess
import zlib
from concurrent.futures import ProcessPoolExecutor

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import graphics, hooks, match
from .motion import catalog as mcatalog, data as mdata, planner as mplanner, renderer as mrender
from .motion import themes as mthemes, transitions as mtrans

FPS = graphics.FPS
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
TITLE_SECONDS = 0.0   # no full-screen chapter cards: the chapter name rides on the footage
SHOT_SECONDS = float(os.getenv("LONGFORM_SHOT_SECONDS", "2.6"))
MAX_MEDIA_SHOT = SHOT_SECONDS * 1.5
TABLE_MAX = 5.0
STAT_SECONDS = 3.2
MUSIC_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "music", "tech")
MUSIC_VOLUME = 0.07
STATUS_RANK = {"confirmed": 0, "reported": 1, "rumor": 2}


# --------------------------------------------------------------- planning ---

def _graphic_seconds(v: dict) -> float:
    if v["kind"] == "table":
        return min(10.0, max(6.0, 2.4 + 0.9 * len(v.get("rows", []))))
    return 4.5


def chapter_status(ch: dict) -> tuple[str | None, str | None]:
    """The least certain claim in a chapter decides its on-screen badge."""
    claims = [c for c in ch.get("claims") or [] if c.get("status") in STATUS_RANK]
    if not claims:
        return None, None
    worst = max(claims, key=lambda c: STATUS_RANK[c["status"]])
    return worst["status"], worst.get("source")


MOTION = mrender.enabled()   # HTML motion graphics (Chromium); the Pillow graphics are the fallback
FULLSCREEN_KINDS = ("table", "card")
GRAPHIC_KINDS = ("table", "stat", "card")
MIN_SHOT = {"table": 3.5, "card": 2.0, "media": 1.2}
if MOTION:
    FULLSCREEN_KINDS = ("table", "card") + tuple(k for k in mcatalog.KINDS if k not in ("title", "table", "callouts"))
    GRAPHIC_KINDS = FULLSCREEN_KINDS
    MIN_SHOT.update({k: mcatalog.min_seconds(k) for k in mcatalog.KINDS if k not in ("table",)})


def time_at(ch: dict, char_index: int) -> float:
    """When the narrator reaches `char_index` of the chapter's narration.
    ch['marks'] ([char, seconds] per sentence, from voice.py) makes this
    exact to the sentence; without them, time is proportional to characters."""
    text = ch.get("narration") or ""
    speech = max(float(ch["duration"]) - 0.35, 0.5)  # voice.py pads 0.35 s
    pts = sorted({(0, 0.0), (len(text), speech), *((int(c), float(t)) for c, t in ch.get("marks") or [])})
    for (c0, t0), (c1, t1) in zip(pts, pts[1:]):
        if c0 <= char_index <= c1:
            return t0 + (t1 - t0) * ((char_index - c0) / (c1 - c0) if c1 > c0 else 0.0)
    return speech


def _anchor(ch: dict, v: dict) -> float | None:
    idx = match.phrase_index(v.get("say") or "", ch.get("narration") or "")
    return time_at(ch, idx) if idx >= 0 else None


def _starts(ch: dict, visuals: list[dict], kinds: list[str], begin: float, total: float) -> list[float] | None:
    """Start time of each visual: when its words are spoken, nudged so every
    shot gets its minimum time. None when they cannot all fit."""
    raw = [_anchor(ch, v) for v in visuals]
    raw[0] = begin
    i = 0
    while i < len(raw):  # visuals without words: spread between timed neighbours
        if raw[i] is not None:
            i += 1
            continue
        j = i
        while j < len(raw) and raw[j] is None:
            j += 1
        lo, hi = raw[i - 1], (raw[j] if j < len(raw) else total)
        for k in range(i, j):
            raw[k] = lo + (hi - lo) * (k - i + 1) / (j - i + 1)
        i = j
    starts = [max(begin, min(r, total)) for r in raw]
    for i in range(1, len(starts)):
        starts[i] = max(starts[i], starts[i - 1] + MIN_SHOT.get(kinds[i - 1], 2.0))
    if starts[-1] + MIN_SHOT.get(kinds[-1], 2.0) > total:
        span, room = starts[-1] - begin, total - MIN_SHOT.get(kinds[-1], 2.0) - begin
        if span <= 0 or room <= 0:
            return None
        starts = [begin + (s - begin) * room / span for s in starts]
    return starts


def _assets(v: dict) -> list[dict]:
    return v.get("assets") or ([v["asset"]] if v.get("asset") else [])


class Cursor:
    """Hands out a product's pictures in turn, across the whole video, so
    consecutive cuts (and later chapters) show different ones."""

    def __init__(self):
        self.used: dict[str, int] = {}
        self.last: str | None = None

    def next(self, v: dict) -> dict:
        assets = _assets(v)
        key = str(v.get("product") or v.get("query") or id(v))
        n = self.used.get(key, 0)
        a = assets[n % len(assets)]
        if len(assets) > 1 and a["path"] == self.last:
            n += 1
            a = assets[n % len(assets)]
        self.used[key] = n + 1
        self.last = a["path"]
        return a


def plan_chapter(ch: dict, index: int, with_title: bool = True, cursor: Cursor = None,
                 fallback: dict = None) -> list[dict]:
    """Shots covering exactly ch['duration'] seconds. Pictures change every
    ~SHOT_SECONDS; each visual starts when its "say" words are spoken; tables
    and name cards are brief; stats are overlays (plan_overlays)."""
    cursor = cursor or Cursor()
    total = float(ch["duration"])
    shots: list[dict] = []
    visuals = [v for v in ch["visuals"] if v.get("kind") in FULLSCREEN_KINDS or _assets(v)]
    media = [v for v in visuals if _assets(v)]
    if not media and fallback and _assets(fallback):
        media = [fallback]
        visuals = [fallback] + visuals
    if not visuals:
        return [{"kind": "card", "visual": {"title": ch.get("title", ""), "label": ""}, "duration": total}]
    kinds = ["media" if _assets(v) else v["kind"] for v in visuals]
    starts = _starts(ch, visuals, kinds, 0.0, total)
    if starts is None:
        step = total / len(visuals)
        starts = [n * step for n in range(len(visuals))]
    ends = starts[1:] + [total]

    shown_callouts: set[int] = set()

    def add_media(v: dict, d: float):
        if (v.get("kind") == "callouts" and MOTION and id(v) not in shown_callouts and d >= 3.6
                and (_assets(v) or [{}])[0].get("type") == "image"):
            shown_callouts.add(id(v))        # the photo, with labels pointing at it, once; plain photo after
            seg = min(d, MIN_SHOT.get("callouts", 4.0) + 1.0)
            if d - seg < MIN_SHOT.get("media", 2.0) * .8:
                seg = d
            shots.append({"kind": "callouts", "visual": v, "asset": cursor.next(v), "duration": seg})
            d -= seg
            if d <= 1e-6:
                return
        # A product with only a picture or two can't carry a long stretch:
        # hold it ~2 cuts per picture, then cut to the headline product.
        few = len(_assets(v)) < 3 and fallback is not None and _assets(fallback) and v is not fallback
        if few:
            keep = min(d, max(SHOT_SECONDS * 2, len(_assets(v)) * SHOT_SECONDS * 2))
            if d - keep >= MIN_SHOT.get("media", 2.0):
                pieces = max(1, round(keep / SHOT_SECONDS))
                for _ in range(pieces):
                    shots.append({"kind": "media", "visual": v, "asset": cursor.next(v),
                                  "duration": keep / pieces, "variant": len(shots)})
                v, d = fallback, d - keep
        pieces = max(1, round(d / SHOT_SECONDS))
        for _ in range(pieces):
            shots.append({"kind": "media", "visual": v, "asset": cursor.next(v), "duration": d / pieces,
                          "variant": len(shots)})

    for n, (v, k, a, b) in enumerate(zip(visuals, kinds, starts, ends)):
        d = b - a
        if k == "media":
            add_media(v, d)
            continue
        hold = TABLE_MAX if k == "table" else max(3.0, MIN_SHOT.get(k, 2.0) + .6)
        if d > hold + MIN_SHOT.get("media", 2.0) and media:
            near = min(media, key=lambda m: abs(visuals.index(m) - n) if m in visuals else 0)
            shots.append({"kind": k, "visual": v, "duration": hold})
            add_media(near, d - hold)
        else:
            shots.append({"kind": k, "visual": v, "duration": d})
    shots[-1]["duration"] += total - sum(s["duration"] for s in shots)
    return shots


def plan_overlays(ch: dict) -> list[dict]:
    """Stats appear over the footage when their words are spoken."""
    total = float(ch["duration"])
    out, free_at = [], 0.0
    if "stat" in FULLSCREEN_KINDS:   # motion graphics draw stats full screen instead
        return out
    stats = [v for v in ch["visuals"] if v.get("kind") == "stat"]
    for n, v in enumerate(stats):
        at = _anchor(ch, v)
        if at is None:
            at = total * (n + 1) / (len(stats) + 1)
        at = max(at, free_at)
        dur = min(STAT_SECONDS, total - at)
        if dur < 1.5:
            continue
        out.append({"spec": v, "start": at, "duration": dur})
        free_at = at + dur + 0.3
    return out


# ----------------------------------------------------------------- frames ---

def _plate(path: str, size, zoom_room: float = 1.12, whole: bool = False) -> Image.Image:
    """A frame slightly larger than the output: the photo contained over a
    blurred, darkened copy of itself, so product shots on white backgrounds
    and portrait photos both fill a 16:9 frame cleanly."""
    w, h = int(size[0] * zoom_room), int(size[1] * zoom_room)
    src = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    ratio_src, ratio_out = src.width / src.height, w / h
    if not whole and abs(ratio_src - ratio_out) / ratio_out < 0.12:
        return ImageOps.fit(src, (w, h), Image.LANCZOS)
    bg = ImageOps.fit(src, (w // 8, h // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6))
    bg = bg.resize((w, h), Image.BILINEAR)
    bg = Image.blend(bg, Image.new("RGB", (w, h), (8, 10, 18)), 0.55)
    if h > w and ratio_src > 1 and not whole:
        # Landscape photo in a Short: contained, it is a thin strip in the
        # middle of the phone. Crop the sides to a near-square, large panel.
        fg = ImageOps.fit(src, (int(w * 0.94), int(h * 0.52)), Image.LANCZOS)
    else:
        fg = ImageOps.contain(src, (int(w * 0.84), int(h * 0.84)), Image.LANCZOS)
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x, y = (w - fg.width) // 2, (h - fg.height) // 2
    ImageDraw.Draw(shadow).rounded_rectangle([x + 10, y + 18, x + fg.width + 10, y + fg.height + 18],
                                             radius=24, fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    out = Image.alpha_composite(bg.convert("RGBA"), shadow)
    mask = Image.new("L", fg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, fg.width, fg.height], radius=18, fill=255)
    out.paste(fg, (x, y), mask)
    return out.convert("RGB")


def _ken_burns(path: str, duration: float, size, variant: int, seed: int, whole: bool = False, skip: int = 0):
    """A moving camera over a still: push in, pull out, pan either way, or
    (photos only) a slow drift over a detail, so a 2-3 s still never sits dead."""
    plate = _plate(path, size, whole=whole)
    pw, ph = plate.size
    w, h = size
    rnd = random.Random(seed * 31 + variant)
    move = variant % (4 if whole else 5)
    ax, ay = rnd.uniform(-1, 1), rnd.uniform(-0.6, 0.6)
    if move == 0:
        z0, z1, p0, p1 = 1.0, 1.12, (0, 0), (ax * 0.4, ay * 0.4)
    elif move == 1:
        z0, z1, p0, p1 = 1.14, 1.0, (ax * 0.4, ay * 0.4), (0, 0)
    elif move == 2:
        z0, z1, p0, p1 = 1.1, 1.1, (-0.9, ay * 0.3), (0.9, ay * 0.3)
    elif move == 3:
        z0, z1, p0, p1 = 1.1, 1.1, (0.9, ay * 0.3), (-0.9, ay * 0.3)
    else:
        z0, z1, p0, p1 = 1.45, 1.6, (ax, ay), (ax * 0.7, ay * 0.7)
    n = max(1, int(round(duration * FPS)))
    for f in range(skip, n):
        t = graphics.ease_in_out(f / max(n - 1, 1)) if move < 4 else f / max(n - 1, 1)
        z = z0 + (z1 - z0) * t
        bw, bh = pw / (1.12 * z), ph / (1.12 * z)
        px = p0[0] + (p1[0] - p0[0]) * t
        py = p0[1] + (p1[1] - p0[1]) * t
        cx = pw / 2 + px * (pw - bw) / 2
        cy = ph / 2 + py * (ph - bh) / 2
        box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
        yield plate.resize((w, h), Image.BILINEAR, box=box)


def _video_frames(path: str, duration: float, size, start: float = 0.0, skip: int = 0):
    w, h = size
    n = max(1, int(round(duration * FPS)))
    start += skip / FPS
    n = max(1, n - skip)
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
          f"fps={FPS},eq=saturation=1.05")
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", path,
         "-vf", vf, "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE)
    frame_bytes = w * h * 3
    last = None
    try:
        for _ in range(n):
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            last = Image.frombytes("RGB", (w, h), buf)
            yield last
            n -= 1
    finally:
        proc.stdout.close()
        proc.wait()
    while n > 0:  # source ended early: hold its last frame
        yield last or Image.new("RGB", (w, h), graphics.BG_TOP)
        n -= 1


def _graphic_frames(shot: dict, size, n: int, look: dict, seed: int, skip: int):
    """Frames of one graphic shot: HTML motion graphic if Chromium works, else the basic Pillow one."""
    kind, v = shot["kind"], shot["visual"]
    data = mdata.normalize(kind, {**v, "asset": shot.get("asset") or v.get("asset")}) or {}
    gtype = shot.get("gtype")
    if gtype and look and mrender.get_renderer() is not None:
        try:
            spec = mrender.build_spec(gtype, shot.get("gvariant", 0), data, size, look, shot["duration"], seed)
            gen = mrender.get_renderer().frames(spec, n, mrender.FPS, start=skip)
            first = next(gen, None)          # the page is mounted (and template errors raised) on the first frame
            if first is not None:
                return itertools.chain([first], gen)
        except Exception as e:  # noqa: BLE001 - a bad graphic must cost one shot its looks, not the chapter
            print(f"[render] motion graphic {gtype} failed, drawing the basic one: {e}")
    basic, spec = mdata.to_basic(kind, data or v)
    d = n / FPS
    gen = {"table": graphics.table_frames, "stat": graphics.stat_frames, "card": graphics.card_frames}[basic](spec, d, size)
    return itertools.islice(gen, skip, None)


def _shot_frames(shot: dict, size, chapter_number: int, chapter_title: str, seed: int, look: dict = None, skip: int = 0):
    """Frames of a shot: its own duration plus `extra` frames that keep playing under the next
    shot's transition, plus two spare. Callers take what they need."""
    d = shot["duration"]
    total = d + (shot.get("extra", 0) + 2) / FPS
    if shot["kind"] == "title":
        return itertools.islice(graphics.title_frames(chapter_number, chapter_title, total, size), skip, None)
    if shot["kind"] != "media":
        return _graphic_frames(shot, size, int(round(total * FPS)), look, seed, skip)
    asset = shot.get("asset") or shot["visual"]["asset"]
    if asset["type"] == "video":
        return _video_frames(asset["path"], total, size, start=(shot.get("variant", 0) * 2.3) % 20, skip=skip)
    return _ken_burns(asset["path"], total, size, shot.get("variant", 0), seed, whole=asset.get("whole", False), skip=skip)


class _Encoder:
    def __init__(self, out_path: str, size):
        self.size = size
        self.proc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-",
             "-c:v", "libx264", "-preset", os.getenv("LONGFORM_X264_PRESET", "veryfast"),
             "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), out_path],
            stdin=subprocess.PIPE)
        self.frames = 0

    def write(self, img: Image.Image):
        if img.size != self.size:
            img = img.resize(self.size)
        self.proc.stdin.write(img.tobytes())
        self.frames += 1

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait() != 0:
            raise RuntimeError("ffmpeg encoder failed")


def _frame_budget(start: float, duration: float) -> int:
    return int(round((start + duration) * FPS)) - int(round(start * FPS))


def _wants(shots: list[dict], start: float, total: float) -> list[int]:
    """Frames each shot occupies on the timeline; they add up to the chapter's exact frame budget."""
    out, t = [], 0.0
    for s in shots:
        out.append(_frame_budget(start + t, s["duration"]))
        t += s["duration"]
    out[-1] = _frame_budget(start, total) - sum(out[:-1])
    return out


def render_chapter(job: dict) -> str:
    """Encodes one chapter's video (no audio). Runs in a worker process."""
    ch, size, out = job["chapter"], tuple(job["size"]), job["out"]
    shots, look = job["shots"], job.get("look")
    captions = job.get("captions") or []
    stat_overlays = job.get("overlays") or []
    status, source = chapter_status(ch)
    enc = _Encoder(out, size)
    wants = job.get("wants") or _wants(shots, job["start"], ch["duration"])
    t_frame = 0
    cap_cache: dict[int, Image.Image] = {}
    first_media = True
    tail: list = []
    last_frame = None
    prev = job.get("prev")
    if prev and shots[0].get("transition"):
        # the previous chapter's last shot keeps playing under this chapter's first frames
        tail = list(itertools.islice(_shot_frames(prev["shot"], size, prev["index"], prev["title"], prev["seed"],
                                                  look=look, skip=prev["want"]), prev["shot"].get("extra", 0)))
    for s_i, shot in enumerate(shots):
        overlay = None
        if shot["kind"] == "media":
            asset = shot.get("asset") or shot["visual"]["asset"]
            ov_path = f"{out}.ov{s_i}.png"
            graphics.overlay_png(ov_path, size, status=status, source=source,
                                 label=asset.get("label") or str(shot["visual"].get("product") or "").upper() or None,
                                 credit=asset.get("credit"),
                                 heading=ch["title"] if first_media and job["index"] > 0 else None,
                                 accent=mplanner.accent_rgb(look) if look else None)
            overlay = Image.open(ov_path).convert("RGBA")
            first_media = False
        want = wants[s_i]
        tr = shot.get("transition")
        n_tr = min(tr["frames"], want, len(tail)) if tr and tail else 0
        tctx = mplanner.transition_ctx(look, tr) if n_tr else None
        last_shot = s_i == len(shots) - 1
        new_tail: list = []
        produced = 0
        for k, frame in enumerate(_shot_frames(shot, size, job["index"], ch["title"], job["seed"] + s_i, look=look)):
            if k >= want:
                if last_shot or k >= want + shot.get("extra", 0):
                    break
                new_tail.append(frame)
                continue
            if k < n_tr:
                frame = mtrans.blend(tr["style"], tail[k], frame, (k + 1) / (n_tr + 1), tctx)
            frame = frame.convert("RGBA")
            if overlay is not None:
                frame.alpha_composite(overlay)
            now_s = t_frame / FPS
            for ov in stat_overlays:
                if ov["start"] <= now_s < ov["start"] + ov["duration"]:
                    frame.alpha_composite(graphics.stat_badge(ov["spec"], now_s - ov["start"], ov["duration"], size))
            if captions:
                cap = next((c for c in captions if c["start"] <= now_s < c["end"]), None)
                if cap is not None:
                    key = id(cap)
                    if key not in cap_cache:
                        p = f"{out}.cap{len(cap_cache)}.png"
                        graphics.caption_png(p, cap["text"], size)
                        cap_cache[key] = Image.open(p).convert("RGBA")
                    frame.alpha_composite(cap_cache[key])
            last_frame = frame.convert("RGB")
            enc.write(last_frame)
            produced += 1
            t_frame += 1
        while produced < want:  # generator came up short: hold the last frame
            enc.write(last_frame if produced else Image.new("RGB", size, graphics.BG_TOP))
            produced += 1
            t_frame += 1
        tail = new_tail
    enc.close()
    return out


def _concat(paths: list[str], out: str, workdir: str) -> str:
    listing = os.path.join(workdir, os.path.basename(out) + ".txt")
    with open(listing, "w") as f:
        for p in paths:
            f.write(f"file '{os.path.abspath(p)}'\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing,
                    "-c", "copy", out], check=True)
    return out


MUSIC_USED: list[str] = []   # track names, for the description's credit line


def _music_track() -> str | None:
    if not os.path.isdir(MUSIC_DIR):
        return None
    tracks = sorted(f for f in os.listdir(MUSIC_DIR) if f.lower().endswith((".mp3", ".m4a", ".wav")))
    if not tracks:
        return None
    pick = random.choice(tracks)
    MUSIC_USED.append(os.path.splitext(pick)[0])
    return os.path.join(MUSIC_DIR, pick)


def music_credit(names: list[str] = None) -> str | None:
    """CC BY 4.0 attribution for the bundled Kevin MacLeod tracks."""
    names = sorted(set(names if names is not None else MUSIC_USED))
    if not names:
        return None
    titles = ", ".join(f'"{n}"' for n in names)
    return (f"Music: {titles} by Kevin MacLeod (incompetech.com), licensed under "
            "Creative Commons: By Attribution 4.0 (creativecommons.org/licenses/by/4.0/)")


def _mux(video: str, audio_paths: list[str], out: str, workdir: str) -> str:
    narration = _concat(audio_paths, os.path.join(workdir, os.path.basename(out) + ".narr.wav"), workdir)
    music = _music_track()
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", video, "-i", narration]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music, "-filter_complex",
                f"[2:a]volume={MUSIC_VOLUME}[m];[m][1:a]sidechaincompress=threshold=0.05:ratio=6[duck];"
                f"[1:a][duck]amix=inputs=2:duration=first:normalize=0[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    return out


def _run_jobs(jobs: list[dict]) -> list[str]:
    workers = max(1, min(len(jobs), int(os.getenv("LONGFORM_WORKERS", str(os.cpu_count() or 2)))))
    if workers == 1:
        return [render_chapter(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(render_chapter, jobs))


# ------------------------------------------------------------ public API ---

def main_visual(script: dict) -> dict | None:
    """The headline product's visual with the most pictures: fills chapters
    that have nothing else to show."""
    pics = [v for ch in script["chapters"] for v in ch["visuals"] if _assets(v)]
    main = script.get("product", "")
    pics.sort(key=lambda v: (not match.matches(main, str(v.get("product") or "")), -len(_assets(v))))
    return pics[0] if pics else None


def video_look(script: dict, slot: int = 0) -> dict:
    """Theme, accent set and motion personality for one video: rotates by date, so consecutive
    days differ. LONGFORM_THEME forces a theme (for previews)."""
    return mthemes.pick_look(slot=slot)


def _video_seed(script: dict) -> int:
    return zlib.crc32(str(script.get("title", "")).encode()) & 0x7fffffff


def _decorate(chapter_shots: list[list[dict]], chapters: list[dict], jobs: list[dict], look: dict, seed: int):
    """Picks graphic variants and transitions across the whole video, then tells each chapter
    job what it needs to blend its first shot with the previous chapter's last one."""
    if not (MOTION and look):
        return
    mplanner.decorate(chapter_shots, look, seed, graphic_kinds=set(GRAPHIC_KINDS) | {"card", "callouts"})
    for i, (job, shots) in enumerate(zip(jobs, chapter_shots)):
        job["look"] = look
        job["wants"] = _wants(shots, job["start"], chapters[i]["duration"])
        if i and shots[0].get("transition"):
            pj, ps = jobs[i - 1], chapter_shots[i - 1]
            job["prev"] = {"shot": ps[-1], "want": pj["wants"][-1], "index": pj["index"],
                           "title": pj["chapter"]["title"], "seed": pj["seed"] + len(ps) - 1}


def render_longform(script: dict, workdir: str, out_path: str, look: dict = None) -> dict:
    jobs, start, chapters_meta = [], 0.0, []
    cursor, fallback = Cursor(), main_visual(script)
    look = look or video_look(script)
    for i, ch in enumerate(script["chapters"]):
        shots = plan_chapter(ch, i, cursor=cursor, fallback=fallback)
        jobs.append({"chapter": ch, "shots": shots, "size": LANDSCAPE, "index": i,
                     "start": start, "seed": i * 97, "overlays": plan_overlays(ch),
                     "out": os.path.join(workdir, f"lf_chapter_{i}.mp4")})
        chapters_meta.append({"title": ch["title"], "start": start})
        start += ch["duration"]
    _decorate([j["shots"] for j in jobs], script["chapters"], jobs, look, _video_seed(script))
    parts = _run_jobs(jobs)
    silent = _concat(parts, os.path.join(workdir, "lf_video.mp4"), workdir)
    _mux(silent, [ch["audio_path"] for ch in script["chapters"]], out_path, workdir)
    return {"path": out_path, "duration": start, "chapters": chapters_meta, "look": look}


def _caption_chunks(ch: dict, words_per: int = 4) -> list[dict]:
    """3-4 word captions timed by time_at(): exact to the sentence when the
    voice engine reported sentence marks, character-proportional within it."""
    text = ch["narration"]
    spans = [(m.start(), m.group(0)) for m in re.finditer(r"\S+", text)]
    out = []
    for i in range(0, len(spans), words_per):
        group = spans[i:i + words_per]
        start = time_at(ch, group[0][0])
        nxt = spans[i + words_per][0] if i + words_per < len(spans) else len(text)
        out.append({"text": " ".join(w for _, w in group), "start": start, "end": time_at(ch, nxt)})
    return out


def pick_short_chapters(script: dict, count: int = 2, min_s: float = 20, max_s: float = 90) -> list[int]:
    """Chapters that stand alone as Shorts: those that open on a real hook
    (agent/longform/hooks.py) first, then the cold open, then the chapters richest in graphics. The final verdict chapter is excluded."""
    chapters = script["chapters"]
    candidates = [i for i, ch in enumerate(chapters[:-1]) if min_s <= ch["duration"] <= max_s]
    product = str(script.get("product") or "")
    score = lambda i: (hooks.good_hook(chapters[i], product), i == 0,
                       sum(v.get("kind") in ("table", "stat") for v in chapters[i]["visuals"]))
    return sorted(candidates, key=score, reverse=True)[:count]


def render_short(script: dict, chapter_index: int, workdir: str, out_path: str, look: dict = None) -> dict:
    ch = script["chapters"][chapter_index]
    shots = plan_chapter(ch, chapter_index, with_title=False, fallback=main_visual(script))
    job = {"chapter": ch, "shots": shots, "size": PORTRAIT, "index": chapter_index,
           "start": 0.0, "seed": 1000 + chapter_index, "overlays": plan_overlays(ch),
           "captions": _caption_chunks(ch),
           "out": os.path.join(workdir, f"short_{chapter_index}_video.mp4")}
    look = look or video_look(script)
    _decorate([shots], [ch], [job], look, _video_seed(script) + chapter_index)
    render_chapter(job)
    _mux(job["out"], [ch["audio_path"]], out_path, workdir)
    return {"path": out_path, "duration": ch["duration"], "chapter": chapter_index, "look": look}


def thumbnail(script: dict, out_path: str) -> str:
    w, h = 1280, 720
    img = graphics.background(w, h).convert("RGBA")
    pics = [v for ch in script["chapters"] for v in ch["visuals"]
            if v.get("asset") and v["asset"]["type"] == "image"]
    main = script.get("product", "")
    # The headline product, from a real image if there is one.
    # Real pictures first (an AI render never fronts the video), then the
    # headline product, then photos over diagrams.
    pics.sort(key=lambda v: (bool(v.get("is_render")), not match.matches(main, str(v.get("product") or "")),
                             bool(v["asset"].get("whole"))))
    hero = pics[0]["asset"]["path"] if pics else None
    if hero:
        src = ImageOps.exif_transpose(Image.open(hero)).convert("RGB")
        fg = ImageOps.contain(src, (int(w * 0.58), int(h * 0.86)), Image.LANCZOS)
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gx, gy = w - fg.width - 40, (h - fg.height) // 2
        ImageDraw.Draw(glow).rectangle([gx, gy, gx + fg.width, gy + fg.height], fill=graphics.ACCENT + (140,))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40)))
        img.paste(fg, (gx, gy))
    text = (script.get("thumbnail_text") or script.get("product", "")).upper()
    words = text.split()
    lines = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)][:3]
    d = ImageDraw.Draw(img)
    y = int(h * 0.5 - len(lines) * 70)
    for n, line in enumerate(lines):
        f = graphics._fit(line, "Black", 132, int(w * 0.5))
        d.text((48, y), line, font=f, fill=graphics.ACCENT_2 if n == len(lines) - 1 else (255, 255, 255),
               stroke_width=6, stroke_fill=(0, 0, 0))
        y += int(f.size * 1.08)
    if any(c.get("status") == "rumor" for ch in script["chapters"] for c in ch.get("claims") or []):
        f = graphics.font("Black", 40)
        d.rounded_rectangle([48, 40, 48 + f.getlength("LEAKED") + 40, 104], radius=10, fill=graphics.STATUS_COLORS["rumor"])
        d.text((68, 72), "LEAKED", font=f, fill=(255, 255, 255), anchor="lm")
    img.convert("RGB").save(out_path, "JPEG", quality=90)
    return out_path


def description(script: dict, chapters_meta: list[dict], credits: list[str]) -> str:
    def stamp(sec: float) -> str:
        sec = int(sec)
        return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"
    lines = [script.get("description", "").strip(), "", "Chapters:"]
    for i, c in enumerate(chapters_meta):
        lines.append(f"{stamp(0 if i == 0 else c['start'])} {c['title']}")
    lines += ["", "Sources:"]
    lines += [f"- {s['name'] or s['title']}: {s['url']}" for s in script.get("sources", [])]
    if music_credit():
        lines += ["", music_credit()]
    if credits:
        lines += ["", "Image and footage credits:"] + [f"- {c}" for c in credits]
    lines += ["", "Rumors and leaks are labelled on screen with who reported them and are not "
              "confirmed by the manufacturer. Images marked CONCEPT RENDER are AI-generated "
              "illustrations, not official product photos."]
    return "\n".join(lines)[:4900]
