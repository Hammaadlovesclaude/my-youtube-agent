"""
Renders a researched, narrated, media-resolved script into:

  * the 16:9 long-form video (1920x1080, 30 fps)
  * vertical Shorts cut from its chapters (1080x1920), with big captions
  * a 1280x720 thumbnail

Every frame is produced in Python (Pillow) and piped into ffmpeg, so photos,
stock clips and motion graphics share one code path. Chapters render in
parallel processes and are joined without re-encoding.
"""
import math
import os
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import graphics

FPS = graphics.FPS
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
TITLE_SECONDS = 2.6
MAX_MEDIA_SHOT = 6.0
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


def plan_chapter(ch: dict, index: int, with_title: bool = True) -> list[dict]:
    """Shots covering exactly ch['duration'] seconds."""
    total = float(ch["duration"])
    shots = []
    title = TITLE_SECONDS if with_title and index > 0 and total > 12 else 0.0
    if title:
        shots.append({"kind": "title", "duration": title})
    visuals = [v for v in ch["visuals"] if v.get("kind") in ("table", "stat") or v.get("asset")]
    graphic_time = sum(_graphic_seconds(v) for v in visuals if v["kind"] in ("table", "stat"))
    media = [v for v in visuals if v["kind"] not in ("table", "stat")]
    remaining = total - title
    scale = 1.0
    if graphic_time > remaining * (0.85 if media else 1.0):
        scale = remaining * (0.85 if media else 1.0) / max(graphic_time, 0.01)
    media_time = remaining - graphic_time * scale
    if not media:
        # Only graphics: stretch them to fill the chapter.
        scale = remaining / max(graphic_time, 0.01)
        media_time = 0.0
    per_visual = media_time / len(media) if media else 0.0
    reps = max(1, math.ceil(per_visual / MAX_MEDIA_SHOT)) if media else 0
    for v in visuals:
        if v["kind"] in ("table", "stat"):
            shots.append({"kind": v["kind"], "visual": v, "duration": _graphic_seconds(v) * scale})
        else:
            for r in range(reps):
                shots.append({"kind": "media", "visual": v, "duration": per_visual / reps, "variant": r})
    # Absorb float error into the last shot so the chapter is exact.
    drift = total - sum(s["duration"] for s in shots)
    shots[-1]["duration"] += drift
    return shots


# ----------------------------------------------------------------- frames ---

def _plate(path: str, size, zoom_room: float = 1.12) -> Image.Image:
    """A frame slightly larger than the output: the photo contained over a
    blurred, darkened copy of itself, so product shots on white backgrounds
    and portrait photos both fill a 16:9 frame cleanly."""
    w, h = int(size[0] * zoom_room), int(size[1] * zoom_room)
    src = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    ratio_src, ratio_out = src.width / src.height, w / h
    if abs(ratio_src - ratio_out) / ratio_out < 0.12:
        return ImageOps.fit(src, (w, h), Image.LANCZOS)
    bg = ImageOps.fit(src, (w // 8, h // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6))
    bg = bg.resize((w, h), Image.BILINEAR)
    bg = Image.blend(bg, Image.new("RGB", (w, h), (8, 10, 18)), 0.55)
    if h > w and ratio_src > 1:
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


def _ken_burns(path: str, duration: float, size, variant: int, seed: int):
    plate = _plate(path, size)
    pw, ph = plate.size
    w, h = size
    rnd = random.Random(seed)
    zoom_in = (variant + seed) % 2 == 0
    z0, z1 = (1.0, 1.1) if zoom_in else (1.1, 1.0)
    # Pan endpoints within the spare margin.
    ax, ay = rnd.uniform(-1, 1), rnd.uniform(-0.6, 0.6)
    n = max(1, int(round(duration * FPS)))
    for f in range(n):
        t = graphics.ease_in_out(f / max(n - 1, 1))
        z = z0 + (z1 - z0) * t
        bw, bh = pw / (1.12 * z), ph / (1.12 * z)
        cx = pw / 2 + ax * (pw - bw) / 2 * (t - 0.5)
        cy = ph / 2 + ay * (ph - bh) / 2 * (t - 0.5)
        box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
        yield plate.resize((w, h), Image.BILINEAR, box=box)


def _video_frames(path: str, duration: float, size, start: float = 0.0):
    w, h = size
    n = max(1, int(round(duration * FPS)))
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


def _shot_frames(shot: dict, size, chapter_number: int, chapter_title: str, seed: int):
    d = shot["duration"]
    if shot["kind"] == "title":
        return graphics.title_frames(chapter_number, chapter_title, d, size)
    if shot["kind"] == "table":
        return graphics.table_frames(shot["visual"], d, size)
    if shot["kind"] == "stat":
        return graphics.stat_frames(shot["visual"], d, size)
    asset = shot["visual"]["asset"]
    if asset["type"] == "video":
        return _video_frames(asset["path"], d, size, start=shot.get("variant", 0) * d)
    return _ken_burns(asset["path"], d, size, shot.get("variant", 0), seed)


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


def render_chapter(job: dict) -> str:
    """Encodes one chapter's video (no audio). Runs in a worker process."""
    ch, size, out = job["chapter"], tuple(job["size"]), job["out"]
    shots = job["shots"]
    captions = job.get("captions") or []
    status, source = chapter_status(ch)
    enc = _Encoder(out, size)
    budget = _frame_budget(job["start"], ch["duration"])
    t_frame = 0
    cap_cache: dict[int, Image.Image] = {}
    first_media = True
    for s_i, shot in enumerate(shots):
        overlay = None
        if shot["kind"] == "media":
            asset = shot["visual"]["asset"]
            ov_path = f"{out}.ov{s_i}.png"
            graphics.overlay_png(ov_path, size, status=status, source=source,
                                 label=asset.get("label"), credit=asset.get("credit"),
                                 heading=ch["title"] if first_media and job["index"] > 0 else None)
            overlay = Image.open(ov_path).convert("RGBA")
            first_media = False
        want = _frame_budget(sum(s["duration"] for s in shots[:s_i]) + job["start"], shot["duration"])
        if s_i == len(shots) - 1:
            want = budget - enc.frames
        produced = 0
        for frame in _shot_frames(shot, size, job["index"], ch["title"], job["seed"] + s_i):
            if produced >= want:
                break
            frame = frame.convert("RGBA")
            if overlay is not None:
                frame.alpha_composite(overlay)
            if captions:
                now = (t_frame) / FPS
                cap = next((c for c in captions if c["start"] <= now < c["end"]), None)
                if cap is not None:
                    key = id(cap)
                    if key not in cap_cache:
                        p = f"{out}.cap{len(cap_cache)}.png"
                        graphics.caption_png(p, cap["text"], size)
                        cap_cache[key] = Image.open(p).convert("RGBA")
                    frame.alpha_composite(cap_cache[key])
            enc.write(frame.convert("RGB"))
            produced += 1
            t_frame += 1
        while produced < want:  # generator came up short: hold a dark frame
            enc.write(Image.new("RGB", size, graphics.BG_TOP))
            produced += 1
            t_frame += 1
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


def _music_track() -> str | None:
    if not os.path.isdir(MUSIC_DIR):
        return None
    tracks = sorted(f for f in os.listdir(MUSIC_DIR) if f.lower().endswith((".mp3", ".m4a", ".wav")))
    return os.path.join(MUSIC_DIR, random.choice(tracks)) if tracks else None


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

def render_longform(script: dict, workdir: str, out_path: str) -> dict:
    jobs, start, chapters_meta = [], 0.0, []
    for i, ch in enumerate(script["chapters"]):
        shots = plan_chapter(ch, i)
        jobs.append({"chapter": ch, "shots": shots, "size": LANDSCAPE, "index": i,
                     "start": start, "seed": i * 97,
                     "out": os.path.join(workdir, f"lf_chapter_{i}.mp4")})
        chapters_meta.append({"title": ch["title"], "start": start})
        start += ch["duration"]
    parts = _run_jobs(jobs)
    silent = _concat(parts, os.path.join(workdir, "lf_video.mp4"), workdir)
    _mux(silent, [ch["audio_path"] for ch in script["chapters"]], out_path, workdir)
    return {"path": out_path, "duration": start, "chapters": chapters_meta}


def _caption_chunks(text: str, duration: float, words_per: int = 4) -> list[dict]:
    """Caption timing proportional to characters: the TTS engines used here
    return no word timings, and character count tracks speech closely enough
    for 3-4 word captions."""
    words = text.split()
    chunks = [" ".join(words[i:i + words_per]) for i in range(0, len(words), words_per)]
    speech = max(duration - 0.35, 0.5)  # voice.py pads 0.35 s of silence
    total_chars = sum(len(c) + 1 for c in chunks) or 1
    t, out = 0.0, []
    for c in chunks:
        d = speech * (len(c) + 1) / total_chars
        out.append({"text": c, "start": t, "end": t + d})
        t += d
    return out


def pick_short_chapters(script: dict, count: int = 2, min_s: float = 20, max_s: float = 90) -> list[int]:
    """Chapters that stand alone as Shorts: the cold open first, then the
    chapters richest in graphics. The final verdict chapter is excluded."""
    chapters = script["chapters"]
    candidates = [i for i, ch in enumerate(chapters[:-1]) if min_s <= ch["duration"] <= max_s]
    score = lambda i: (i == 0, sum(v.get("kind") in ("table", "stat") for v in chapters[i]["visuals"]))
    return sorted(candidates, key=score, reverse=True)[:count]


def render_short(script: dict, chapter_index: int, workdir: str, out_path: str) -> dict:
    ch = script["chapters"][chapter_index]
    shots = plan_chapter(ch, chapter_index, with_title=False)
    job = {"chapter": ch, "shots": shots, "size": PORTRAIT, "index": chapter_index,
           "start": 0.0, "seed": 1000 + chapter_index,
           "captions": _caption_chunks(ch["narration"], ch["duration"]),
           "out": os.path.join(workdir, f"short_{chapter_index}_video.mp4")}
    render_chapter(job)
    _mux(job["out"], [ch["audio_path"]], out_path, workdir)
    return {"path": out_path, "duration": ch["duration"], "chapter": chapter_index}


def thumbnail(script: dict, out_path: str) -> str:
    w, h = 1280, 720
    img = graphics.background(w, h).convert("RGBA")
    hero = next((v["asset"]["path"] for ch in script["chapters"] for v in ch["visuals"]
                 if v.get("asset") and v["asset"]["type"] == "image"), None)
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
    if credits:
        lines += ["", "Image and footage credits:"] + [f"- {c}" for c in credits]
    lines += ["", "Rumors and leaks are labelled on screen with who reported them and are not "
              "confirmed by the manufacturer. Images marked CONCEPT RENDER are AI-generated "
              "illustrations, not official product photos."]
    return "\n".join(lines)[:4900]
