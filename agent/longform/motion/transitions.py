"""
Transitions between two shots, built from the real outgoing and incoming
frames (numpy; no browser). `blend(style, a, b, p, ctx)` returns the frame at
progress p in (0, 1) where `a` is the outgoing frame and `b` the incoming one.

ctx: dict(accent=(r,g,b), ink=(r,g,b), shape=theme shape, dir=0..3, seed=int)
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

_grids: dict = {}


def _grid(w, h):
    if (w, h) not in _grids:
        x = (np.arange(w, dtype=np.float32) / max(w - 1, 1))[None, :].repeat(h, 0)
        y = (np.arange(h, dtype=np.float32) / max(h - 1, 1))[:, None].repeat(w, 1)
        _grids.clear()
        _grids[(w, h)] = (x, y)
    return _grids[(w, h)]


def _io(p):
    return 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2


def _out(p):
    return 1 - (1 - p) ** 3


def _mix(a, b, m):
    """Blend by a float mask m (h, w) in [0, 1]."""
    wgt = (np.clip(m, 0, 1) * 256).astype(np.uint16)[..., None]
    return ((a.astype(np.uint16) * (256 - wgt) + b.astype(np.uint16) * wgt) >> 8).astype(np.uint8)


def _hard(a, b, m):
    return np.where(m[..., None], b, a)


def _soft_edge(field, edge, feather):
    """field < edge -> 1 (incoming), with a soft border of `feather`."""
    return np.clip((edge - field) / max(feather, 1e-4) + .5, 0, 1)


def _scale(img, s, cx=.5, cy=.5):
    h, w = img.shape[:2]
    pil = Image.fromarray(img)
    bw, bh = w / s, h / s
    x0, y0 = (w - bw) * cx, (h - bh) * cy
    return np.asarray(pil.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + bw, y0 + bh)))


def _blur_h(img, k):
    """Horizontal smear: cheap motion blur by down/up-sampling along x."""
    h, w = img.shape[:2]
    k = max(1, int(k))
    if k <= 1:
        return img
    small = Image.fromarray(img).resize((max(2, w // k), h), Image.BILINEAR)
    return np.asarray(small.resize((w, h), Image.BILINEAR))


def _blur(img, r):
    return np.asarray(Image.fromarray(img).filter(ImageFilter.GaussianBlur(r)))


# ------------------------------------------------------------------ styles ---

def push(a, b, p, c):
    h, w = a.shape[:2]
    p = _io(p); d = c["dir"] % 4
    out = np.empty_like(a)
    if d == 0:
        s = int(w * p); out[:, :w - s] = a[:, s:]; out[:, w - s:] = b[:, :s]
    elif d == 1:
        s = int(w * p); out[:, s:] = a[:, :w - s]; out[:, :s] = b[:, w - s:]
    elif d == 2:
        s = int(h * p); out[:h - s] = a[s:]; out[h - s:] = b[:s]
    else:
        s = int(h * p); out[s:] = a[:h - s]; out[:s] = b[h - s:]
    return out


def slide_over(a, b, p, c):
    h, w = a.shape[:2]
    p = _out(p); out = a.copy(); s = int(w * p)
    if s > 0:
        sh = max(1, int(w * .03)); lo = max(0, w - s - sh)
        dark = (a[:, lo:w - s].astype(np.uint16) * 120 >> 8).astype(np.uint8) if w - s > lo else None
        if dark is not None and dark.size:
            out[:, lo:w - s] = dark
        out[:, w - s:] = b[:, :s]
    return out


def reveal_under(a, b, p, c):
    h, w = a.shape[:2]
    p = _io(p); out = b.copy(); s = int(h * p)
    if s < h:
        out[:h - s] = a[s:]
        out[h - s:h - s + 3] = np.array(c["accent"], dtype=np.uint8)
    return out


def zoom_through(a, b, p, c):
    q = _io(p)
    if q < .5:
        k = q * 2
        f = _blur_h(_scale(a, 1 + 1.6 * k ** 2), 1 + 14 * k)
        return _mix(f, _scale(b, 1.6), np.full(f.shape[:2], k ** 3, np.float32))
    return _scale(b, 1.6 - .6 * _out((q - .5) * 2))


def zoom_cross(a, b, p, c):
    q = _io(p)
    return _mix(_scale(a, 1 + .12 * q), _scale(b, 1.35 - .35 * q), np.full(a.shape[:2], q, np.float32))


def shutter(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h)
    n = 8; q = _io(p)
    f = (y * n) % 1 if c["dir"] % 2 == 0 else (x * n) % 1
    return _hard(a, b, f < q)


def split(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p); out = b.copy()
    if c["dir"] % 2 == 0:
        s = int(h / 2 * q); out[:h // 2 - s] = a[s:h // 2]; out[h // 2 + s:] = a[h // 2:h - s]
    else:
        s = int(w / 2 * q); out[:, :w // 2 - s] = a[:, s:w // 2]; out[:, w // 2 + s:] = a[:, w // 2:w - s]
    return out


def mask_reveal(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p); ar = w / h
    dx, dy = (x - .5) * ar, (y - .5)
    shape = c.get("shape", "circle")
    if shape == "circle":
        f, e = np.sqrt(dx * dx + dy * dy), q * 1.2 * ar * .62
    elif shape == "diamond":
        f, e = np.abs(dx) + np.abs(dy), q * 1.9
    elif shape == "hex":
        f, e = np.maximum(np.abs(dx) * .866 + np.abs(dy) * .5, np.abs(dy)), q * 1.15
    elif shape == "slash":
        return _mix(a, b, _soft_edge(x + y * .35, q * 1.35, .02))
    elif shape == "bars":
        f = ((x * 14) % 1); e = q * 1.0
        return _hard(a, b, f < e)
    else:
        f, e = np.maximum(np.abs(dx), np.abs(dy)), q * ar * .62
    ring = np.abs(f - e) < .006
    out = _mix(a, b, _soft_edge(f, e, .01))
    out[ring] = np.array(c["accent"], np.uint8)
    return out


def block_wipe(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p) * 1.5
    nx, ny = 16, 9
    bx, by = np.floor(x * nx * .99999), np.floor(y * ny * .99999)
    order = (bx / nx + by / ny) / 2 if c["dir"] % 2 == 0 else (bx / nx + (1 - by / ny)) / 2
    t = np.clip(q - order * .9, 0, .5) / .5
    flash = (t > 0) & (t < .5)
    out = _hard(a, b, t >= .5)
    out[flash] = np.array(c["accent"], np.uint8)
    return out


def pixelate(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p)
    src = a if q < .5 else b
    k = max(1, min(80, 1 + int(90 * (1 - abs(2 * q - 1)) ** 1.4)))
    small = Image.fromarray(src).resize((max(2, w // k), max(2, h // k)), Image.BILINEAR if k < 3 else Image.BOX)
    return np.asarray(small.resize((w, h), Image.NEAREST))


def glitch(a, b, p, c):
    h, w = a.shape[:2]; rnd = np.random.RandomState(c["seed"] + int(p * 30))
    src = (a if p < .5 + .08 * rnd.rand() else b).copy()
    out = src.copy(); n = int(8 + 18 * math.sin(p * math.pi))
    for _ in range(n):
        y0 = rnd.randint(0, h - 4); hh = rnd.randint(4, max(5, h // 12)); dx = rnd.randint(-w // 8, w // 8)
        out[y0:y0 + hh] = np.roll(src[y0:y0 + hh], dx, axis=1)
    s = int(w * .012 * math.sin(p * math.pi))
    if s:
        out[..., 0] = np.roll(out[..., 0], s, axis=1); out[..., 2] = np.roll(out[..., 2], -s, axis=1)
    out[::3] = (out[::3].astype(np.uint16) * 200 >> 8).astype(np.uint8)
    return out


def whip_blur(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p); s = int(w * q)
    k = 2 + int(70 * math.sin(q * math.pi))
    comb = np.empty_like(a)
    d = 1 if c["dir"] % 2 == 0 else -1
    if d == 1:
        comb[:, :w - s] = a[:, s:]; comb[:, w - s:] = b[:, :s]
    else:
        comb[:, s:] = a[:, :w - s]; comb[:, :s] = b[:, w - s:]
    return _blur_h(comb, k)


def ink_sweep(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p)
    f = x * .85 + y * .3 if c["dir"] % 2 == 0 else (1 - x) * .85 + y * .3
    lead, trail = q * 1.4 - .05, q * 1.4 - .35
    out = _hard(a, b, f < trail)
    slab = (f >= trail) & (f < lead)
    out[slab] = np.array(c["accent"], np.uint8)
    return out


def dip_flash(a, b, p, c):
    q = _io(p); col = np.array(c["accent"], np.uint8)
    k = 1 - abs(2 * q - 1)
    base = _mix(a, b, np.full(a.shape[:2], 1.0 if q > .5 else 0.0, np.float32))
    return _mix(base, np.broadcast_to(col, base.shape).copy(), np.full(a.shape[:2], min(1, k ** 2.2 * 1.05), np.float32))


def radial_wipe(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p)
    ang = (np.arctan2(y - .5, (x - .5) * w / h) + math.pi) / (2 * math.pi)
    return _mix(a, b, _soft_edge(ang, q * 1.02, .012))


def bars_stagger(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p) * 1.6
    n = 12; i = np.floor(x * n * .99999); tcol = np.clip(q - (i / n) * .6, 0, 1)
    up = (i % 2 == 0) if c["dir"] % 2 == 0 else np.ones_like(i, bool)
    m = np.where(up, y < tcol, (1 - y) < tcol)
    return _hard(a, b, m)


def rgb_split(a, b, p, c):
    q = _io(p); s = int(a.shape[1] * .03 * math.sin(q * math.pi))
    out = np.empty_like(a)
    for ch, off in enumerate((s, 0, -s)):
        m = np.full(a.shape[:2], min(1, max(0, q * 1.4 - .2 + ch * .0)), np.float32)
        out[..., ch] = _mix(np.roll(a, off, 1), np.roll(b, off, 1), m)[..., ch]
    return out


def ripple(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p); amp = int(w * .05 * math.sin(q * math.pi))
    rows = (np.sin(np.arange(h) / h * 14 + q * 9) * amp).astype(int)
    idx = (np.arange(w)[None, :] - rows[:, None]) % w
    ar, br = np.take_along_axis(a, idx[..., None].repeat(3, 2), 1), np.take_along_axis(b, idx[..., None].repeat(3, 2), 1)
    return _mix(ar, br, np.full((h, w), q, np.float32))


def scan_line(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p); y = int(h * q); out = a.copy()
    out[:y] = b[:y]
    t = max(0, y - 3)
    out[t:min(h, y + 3)] = np.array(c["accent"], np.uint8)
    out[min(h, y + 3):min(h, y + 40)] = (out[min(h, y + 3):min(h, y + 40)].astype(np.uint16) * 190 >> 8).astype(np.uint8)
    return out


def dissolve(a, b, p, c):
    h, w = a.shape[:2]; rnd = np.random.RandomState(c["seed"] % 997)
    noise = rnd.rand(h // 6 + 1, w // 6 + 1).astype(np.float32)
    noise = np.asarray(Image.fromarray((noise * 255).astype(np.uint8)).resize((w, h), Image.NEAREST)).astype(np.float32) / 255
    return _hard(a, b, noise < _io(p) * 1.04)


def stripe_wipe(a, b, p, c):
    h, w = a.shape[:2]; x, y = _grid(w, h); q = _io(p)
    d = (x * w + y * h * .7) / (w + h * .7); band = ((d * 9) % 1)
    return _hard(a, b, (band < .5) & (d < q * 1.5 - .25) | (d < q * 1.5 - .5))


def card_lift(a, b, p, c):
    """The outgoing picture shrinks into a framed card over the incoming graphic, then drops away."""
    h, w = a.shape[:2]; q = _io(p)
    base = b.copy()
    k1 = min(1, q / .55); k2 = max(0, (q - .55) / .45)
    s = 1 - .42 * _out(k1) - .2 * k2
    cw, ch = int(w * s), int(h * s)
    cx = int(w * (.5 - .12 * _out(k1))); cy = int(h * .5)
    img = Image.fromarray(a).resize((max(cw, 2), max(ch, 2)), Image.BILINEAR)
    pil = Image.fromarray(base)
    d = ImageDraw.Draw(pil, "RGBA")
    pad = max(6, int(w * .008)); x0, y0 = cx - cw // 2, cy - ch // 2
    d.rectangle([x0 + 18, y0 + 24, x0 + cw + 18, y0 + ch + 24], fill=(0, 0, 0, 110))
    d.rectangle([x0 - pad, y0 - pad, x0 + cw + pad, y0 + ch + pad], fill=tuple(c["accent"]) + (255,))
    pil.paste(img, (x0, y0))
    out = np.asarray(pil)
    if k2 > 0:
        out = _mix(out, b, np.full((h, w), _out(k2), np.float32))
    return out


STYLES = {
    "push": push, "slide_over": slide_over, "reveal_under": reveal_under, "zoom_through": zoom_through,
    "zoom_cross": zoom_cross, "shutter": shutter, "split": split, "mask_reveal": mask_reveal,
    "block_wipe": block_wipe, "pixelate": pixelate, "glitch": glitch, "whip_blur": whip_blur,
    "ink_sweep": ink_sweep, "dip_flash": dip_flash, "radial_wipe": radial_wipe, "bars_stagger": bars_stagger,
    "rgb_split": rgb_split, "ripple": ripple, "scan_line": scan_line, "dissolve": dissolve,
    "stripe_wipe": stripe_wipe, "card_lift": card_lift,
}
NAMES = list(STYLES)


def blend(style, a, b, p, ctx):
    """a, b: PIL images or arrays (same size); returns a PIL image."""
    aa = np.asarray(a.convert("RGB")) if hasattr(a, "convert") else a
    bb = np.asarray(b.convert("RGB")) if hasattr(b, "convert") else b
    p = min(max(p, 0.0), 1.0)
    return Image.fromarray(np.ascontiguousarray(STYLES[style](aa, bb, p, ctx)))
