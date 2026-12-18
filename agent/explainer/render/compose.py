"""Per-beat frame composition, transitions and the per-chapter render worker."""
import json
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .design import (A, ACCENT, BG, GREY, RED, WHITE, Canvas, Film, clamp, ease_in, ease_out)
from .media import Clip, Photo, find_asset, plan_speed, source_time, PHOTO_EXT, VIDEO_EXT
from .mg import render_mg
from .tools import FFMPEG

DISSOLVE = 6
WHIP = 5
VIDEO_TYPES = ("blender", "gemini")


def hblur(a, L):
    """horizontal box blur (wraps at the edges) via cumulative sums"""
    if L <= 0:
        return a
    p = np.concatenate([a[:, -L:], a, a[:, :L]], axis=1).astype(np.int32)
    cs = np.cumsum(p, axis=1, dtype=np.int32)
    cs = np.concatenate([np.zeros_like(cs[:, :1]), cs], axis=1)
    k = 2 * L + 1
    return ((cs[:, k:] - cs[:, :-k]) // k).astype(np.uint8)


def whip(frame, dx, blur):
    return hblur(np.roll(frame, int(dx), axis=1), int(blur))


def whip_params(i, n, W, outgoing):
    """i-th frame (0-based) of an n-frame whip; returns (dx, blur px)"""
    if outgoing:
        p = (i + 1) / n
        return -ease_in(p) * 0.5 * W, W * (0.012 + 0.07 * p)
    p = (i + 1) / n
    return (1 - ease_out(p)) * 0.5 * W, W * (0.012 + 0.07 * (1 - p))


def wrap_canvas(ctx, arr):
    C = Canvas(ctx.W, ctx.H)
    C.im = Image.fromarray(arr)
    C.d = ImageDraw.Draw(C.im)
    return C


class Ctx:
    def __init__(self, plan, work_dir):
        self.plan = plan
        self.W, self.H, self.fps = plan["W"], plan["H"], plan["fps"]
        self.assets = Path(plan["assets_dir"])
        self.work = Path(work_dir)
        self.film = Film(self.W, self.H)
        self.missing = set()


# ------------------------------------------------------------------ overlays --
def overlay_lower_third(C, text, t, dur):
    name, _, role = text.partition(",")
    name, role = name.strip(), role.strip()
    t0, t_end = 0.6, min(dur - 0.15, 6.0)
    if t < t0:
        return
    pw = max(C.measure(name, "text", 56, 700), C.measure(role, "text", 38, 500) if role else 0) + 96
    grow = ease_out(clamp((t - t0) / 0.5)) * (1 - ease_in(clamp((t - (t_end - 0.4)) / 0.4)))
    if grow <= 0.01:
        return
    x0, y0, h = 96, 820, 150 if role else 110
    C.rect(x0, y0, x0 + 12, y0 + h, fill=ACCENT, alpha=grow)
    C.rect(x0 + 12, y0, x0 + 12 + pw * grow, y0 + h, fill=BG, alpha=0.86 * grow)
    a = clamp((grow - 0.4) / 0.6)
    C.text(x0 + 48, y0 + (68 if role else 74), name, "text", 56, WHITE, alpha=a, weight=700, rise=(1 - a) * 30)
    if role:
        C.text(x0 + 48, y0 + 120, role, "text", 38, GREY, alpha=a, weight=500, rise=(1 - a) * 30)


def overlay_tag(C, text, t):
    a = A(t, 0.5, 0.6) * 0.85
    if a <= 0.01:
        return
    s = text.upper()
    w = C.measure(s, "text", 36, 600, tracking=5)
    x1, y1 = 1920 - 72, 1080 - 64
    C.rect(x1 - w - 40, y1 - 62, x1, y1, fill=BG, alpha=0.55 * a)
    C.rect(x1 - w - 40, y1 - 62, x1 - w - 38, y1, fill=ACCENT, alpha=a)
    C.text(x1 - 20, y1 - 18, s, "text", 36, WHITE, alpha=a, weight=600, tracking=5, anchor="rs")


def overlay_chapter(C, title, tc):
    if tc < 0.1 or tc > 3.3:
        return
    a = ease_out(clamp((tc - 0.1) / 0.5)) * (1 - clamp((tc - 2.7) / 0.6))
    s = title.upper()
    w = C.measure(s, "text", 36, 700, tracking=4)
    slide = (1 - ease_out(clamp((tc - 0.1) / 0.6))) * 70
    x0, y0 = 72 - slide, 64
    C.rect(x0, y0, x0 + w + 64, y0 + 92, fill=BG, alpha=0.62 * a)
    C.hline(x0 + 32, x0 + 32 + 72 * ease_out(clamp((tc - 0.15) / 0.5)), y0 + 24, ACCENT, 2, alpha=a)
    C.text(x0 + 32, y0 + 70, s, "text", 36, WHITE, alpha=a, weight=700, tracking=4)


# --------------------------------------------------------------- beat state --
class BeatState:
    def __init__(self, ctx, beat):
        self.ctx, self.beat = ctx, beat
        v = beat["visual"]
        self.v = v
        self.typ = v["type"]
        self.n = beat["end_frame"] - beat["start_frame"]
        self.dur = self.n / ctx.fps
        self.obj = None
        self.missing = None
        if self.typ == "photo":
            p = find_asset(ctx.assets, v.get("asset", ""), PHOTO_EXT)
            if p:
                self.obj = Photo(p, ctx.W, ctx.H)
            else:
                self.missing = v.get("asset", "?")
        elif self.typ in VIDEO_TYPES:
            p = find_asset(ctx.assets, v.get("asset", ""), VIDEO_EXT)
            if p:
                self.obj = Clip(p, ctx.W, ctx.H, ctx.work / "clips")
            else:
                self.missing = v.get("asset", "?")

    def base(self, j):
        """frame without overlays/chapter effects, uint8 (H,W,3)"""
        ctx, beat = self.ctx, self.beat
        t = j / ctx.fps
        gidx = beat["start_frame"] + j
        film_t = gidx / ctx.fps
        if self.typ == "mg":
            C = Canvas(ctx.W, ctx.H)
            render_mg(C, self.v, t, self.dur)
            return ctx.film.apply(C.to_array(), film_t, gidx)
        if self.missing:
            C = Canvas(ctx.W, ctx.H)
            ext = "mp4" if self.typ in VIDEO_TYPES else "jpg"
            C.hline(150, 1770, 470, RED, 2, alpha=A(t, 0.0, 0.5))
            C.text(150, 640, f"MISSING: {self.missing}", "num", 170, RED, alpha=A(t, 0.1, 0.5), maxw=1620)
            C.text(150, 730, f"assets/{self.missing}.{ext}  ({self.typ})", "mono", 40, GREY, alpha=A(t, 0.3, 0.5))
            return ctx.film.apply(C.to_array(), film_t, gidx)
        if self.typ == "photo":
            direction = 1 if beat["index"] % 2 == 0 else -1
            return ctx.film.apply(self.obj.frame(t, self.dur, direction), film_t, gidx, grain=True)
        # video clip
        off = beat.get("offset_frac", 0.0) * self.obj.dur
        speed = plan_speed(self.obj.dur, self.dur, off)
        src = source_time(t, self.obj.dur, self.dur, off)
        return self.obj.frame_at(src, blend=speed < 0.99)

    def overlays(self, arr, j, chapter_t):
        ctx, beat, v = self.ctx, self.beat, self.v
        t = j / ctx.fps
        need = bool(v.get("lower_third")) or bool(v.get("label")) or (0.1 < chapter_t < 3.3 and beat["chapter"] > 0)
        if not need:
            return arr
        C = wrap_canvas(ctx, arr)
        if v.get("lower_third"):
            overlay_lower_third(C, str(v["lower_third"]), t, self.dur)
        if v.get("label") and self.typ in VIDEO_TYPES:
            overlay_tag(C, str(v["label"]), t)
        if beat["chapter"] > 0 and chapter_t < 3.4:
            overlay_chapter(C, beat["chapter_title"], chapter_t)
        return np.asarray(C.im)

    def frame(self, j, chapter_t):
        return self.overlays(self.base(j), j, chapter_t)


def blend(a, b, w):
    return (a.astype(np.float32) * (1 - w) + b.astype(np.float32) * w).astype(np.uint8)


# ------------------------------------------------------------- chapter worker --
def encoder_cmd(W, H, fps, out, draft):
    crf, preset = ("27", "ultrafast") if draft else ("18", "fast")
    return [FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
            "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-c:v", "libx264", "-preset", preset, "-crf", crf, "-threads", "2", "-g", "60", "-keyint_min", "60",
            "-sc_threshold", "0", "-r", str(fps), "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-color_range", "tv", "-an", str(out)]


def render_chapter(job):
    plan_path, ci, out_path = job
    plan = json.load(open(plan_path))
    ctx = Ctx(plan, Path(plan_path).parent)
    beats = [b for b in plan["beats"] if b["chapter"] == ci]
    n_chapters = plan["n_chapters"]
    ch_start = beats[0]["start_frame"]
    total = beats[-1]["end_frame"] - ch_start
    proc = subprocess.Popen(encoder_cmd(ctx.W, ctx.H, ctx.fps, out_path, plan["draft"]), stdin=subprocess.PIPE)
    t_start = time.time()
    prev = None
    done = 0
    try:
        for bi, beat in enumerate(beats):
            st = BeatState(ctx, beat)
            if st.missing:
                ctx.missing.add(st.missing)
            dissolve_from = None
            if prev is not None and (st.typ in VIDEO_TYPES or prev.typ in VIDEO_TYPES):
                pj = prev.n - 1
                dissolve_from = prev.frame(pj, (prev.beat["start_frame"] + pj - ch_start) / ctx.fps)
            for j in range(st.n):
                gf = beat["start_frame"] + j
                f = st.frame(j, (gf - ch_start) / ctx.fps)
                if dissolve_from is not None and j < DISSOLVE:
                    f = blend(dissolve_from, f, (j + 1) / (DISSOLVE + 1))
                if bi == 0 and ci > 0 and j < WHIP:
                    f = whip(f, *whip_params(j, WHIP, ctx.W, False))
                if bi == len(beats) - 1 and ci < n_chapters - 1 and j >= st.n - WHIP:
                    f = whip(f, *whip_params(j - (st.n - WHIP), WHIP, ctx.W, True))
                proc.stdin.write(np.ascontiguousarray(f).tobytes())
                done += 1
                if done == 45:
                    el = time.time() - t_start
                    print(f"[ch{ci}] first 45 frames in {el:.1f}s ({45 / el:.1f} fps/worker)", flush=True)
            prev = st
        proc.stdin.close()
        rc = proc.wait()
        if rc:
            raise RuntimeError(f"ffmpeg failed for chapter {ci}")
    except BaseException:
        proc.kill()
        raise
    el = time.time() - t_start
    return {"chapter": ci, "frames": total, "seconds": el, "missing": sorted(ctx.missing)}
