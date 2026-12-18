"""Asset lookup, video retiming (pure functions) and the photo / clip renderers."""
import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from .design import BG
from .tools import FFMPEG, FFPROBE

PHOTO_EXT = (".jpg", ".jpeg", ".png")
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
MIN_SPEED = 0.6
SECOND_USE_OFFSET = 0.5        # fraction of the clip a repeated asset starts from


def find_asset(assets_dir, name, exts):
    for e in exts:
        p = Path(assets_dir) / f"{name}{e}"
        if p.exists():
            return p
    return None


# ------------------------------------------------------- video retiming (pure)
def pingpong(x, length):
    """Triangle wave: 0 -> length -> 0 -> ..."""
    if length <= 0:
        return 0.0
    m = x % (2 * length)
    return m if m <= length else 2 * length - m


def plan_speed(clip_dur, beat_dur, offset=0.0):
    """Playback speed: 1.0 if the clip (from offset) covers the beat, else slowed
    down to at most MIN_SPEED so that it just covers it."""
    avail = max(clip_dur - offset, 1e-6)
    if avail >= beat_dur:
        return 1.0
    return max(MIN_SPEED, avail / beat_dur)


def source_time(t, clip_dur, beat_dur, offset=0.0):
    """Source timestamp (seconds) to show at output time t of a beat of length beat_dur."""
    s = plan_speed(clip_dur, beat_dur, offset)
    return pingpong(offset + s * t, clip_dur)


def first_use_offsets(visuals, clip_durs=None):
    """visuals: list of (type, asset) in order. Returns the start offset fraction per entry:
    0 for the first use of an asset, SECOND_USE_OFFSET for repeats."""
    seen, out = {}, []
    for typ, asset in visuals:
        if typ not in ("blender", "gemini") or not asset:
            out.append(0.0)
            continue
        n = seen.get(asset, 0)
        seen[asset] = n + 1
        out.append(0.0 if n == 0 else SECOND_USE_OFFSET * (1 if n % 2 else 0.5))
    return out


# ------------------------------------------------------------- clip frames --
def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=r_frame_rate:format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    num, den = j["streams"][0]["r_frame_rate"].split("/")
    fps = float(num) / float(den or 1)
    return float(j["format"]["duration"]), min(fps, 60.0) or 30.0


class Clip:
    """Clip normalised once to cover-cropped JPEG frames (random access, small on disk)."""

    def __init__(self, path, W, H, cache_dir):
        self.path, self.W, self.H = Path(path), W, H
        st = self.path.stat()
        key = hashlib.sha1(f"{self.path.resolve()}|{st.st_size}|{st.st_mtime_ns}|{W}x{H}".encode()).hexdigest()[:12]
        self.dir = Path(cache_dir) / f"{self.path.stem}_{key}"
        meta = self.dir / "meta.json"
        if not meta.exists():
            self.dir.mkdir(parents=True, exist_ok=True)
            dur, fps = probe(self.path)
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(self.path), "-an",
                            "-vf", f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                            "-q:v", "2", str(self.dir / "%05d.jpg")], check=True)
            n = len(list(self.dir.glob("*.jpg")))
            meta.write_text(json.dumps({"dur": dur, "fps": fps, "n": n}))
        m = json.loads(meta.read_text())
        self.dur, self.fps, self.n = m["dur"], m["fps"], m["n"]
        self._cache = {}

    def _load(self, i):
        i = min(max(i, 0), self.n - 1)
        if i not in self._cache:
            if len(self._cache) > 6:
                self._cache.pop(next(iter(self._cache)))
            self._cache[i] = np.asarray(Image.open(self.dir / f"{i + 1:05d}.jpg").convert("RGB"))
        return self._cache[i]

    def frame_at(self, src_t, blend=False):
        x = max(0.0, src_t * self.fps)
        i = int(math.floor(x + 1e-6))
        w = x - i
        if not blend or w < 0.03:
            return self._load(i)
        if w > 0.97:
            return self._load(i + 1)
        a, b = self._load(i), self._load(i + 1)
        return (a.astype(np.float32) * (1 - w) + b.astype(np.float32) * w).astype(np.uint8)


# ------------------------------------------------------------------- photos --
class Photo:
    """Blurred, darkened cover background + fitted photo with shadow, Ken Burns per frame."""

    def __init__(self, path, W, H):
        self.W, self.H = W, H
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        k = W / 1920
        # background: cover-fit, blur, darken
        tiny = ImageOps.fit(img, (max(64, W // 4), max(36, H // 4)), Image.BILINEAR)
        tiny = tiny.filter(ImageFilter.GaussianBlur(10))
        bg = np.asarray(tiny.resize((int(W * 1.12), int(H * 1.12)), Image.BICUBIC)).astype(np.float32)
        self.bg = Image.fromarray(np.clip(bg * 0.34 + np.array(BG, np.float32) * 0.18, 0, 255).astype(np.uint8))
        # foreground: fit (never crop) inside a safe box
        bw, bh = int(W * 0.80), int(H * 0.76)
        s = min(bw / img.width, bh / img.height, 2.5)
        fw, fh = max(2, int(img.width * s)), max(2, int(img.height * s))
        fg = img.resize((fw, fh), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        x0, y0 = (W - fw) // 2, (H - fh) // 2 - int(14 * k)
        shadow = Image.new("L", (W, H), 0)
        shadow.paste(210, (x0, y0 + int(26 * k), x0 + fw, y0 + fh + int(26 * k)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(2, 30 * k)))
        layer.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), shadow)
        layer.paste(fg, (x0, y0))
        self.layer = layer
        self.rect = (x0, y0, x0 + fw, y0 + fh)

    def frame(self, t, dur, direction=1):
        W, H = self.W, self.H
        p = min(max(t / max(dur, 1e-6), 0), 1)
        z = 1.0 + 0.08 * (p if direction > 0 else 1 - p)
        pan = (p - 0.5) * 24 * (W / 1920) * direction
        zb = 1.0 + 0.03 * (p if direction > 0 else 1 - p)
        # background (1.12x pre-scaled): crop centre, tiny parallax
        bw, bh = self.bg.size
        cw, ch = W / zb, H / zb
        bx = (bw - cw) / 2 - pan * 0.4
        by = (bh - ch) / 2
        bg = self.bg.transform((W, H), Image.AFFINE, (cw / W, 0, bx, 0, ch / H, by), Image.BILINEAR)
        cx, cy = W / 2, H / 2
        fgl = self.layer.transform((W, H), Image.AFFINE,
                                   (1 / z, 0, cx - cx / z - pan / z, 0, 1 / z, cy - cy / z), Image.BICUBIC)
        bg.paste(fgl, (0, 0), fgl)
        return np.asarray(bg)
