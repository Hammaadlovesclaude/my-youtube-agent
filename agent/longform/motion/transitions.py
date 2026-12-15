"""
Transitions between two shots, built from the real outgoing and incoming
frames (numpy + PIL; no browser). `blend(style, a, b, p, ctx)` returns the frame
at progress p where `a` is the outgoing frame and `b` the incoming one; p<=0 is
exactly `a` and p>=1 exactly `b`.

ctx: dict(accent=(r,g,b), ink=(r,g,b), shape=theme shape, dir=0..3, seed=int)
dir is the direction of travel: 0 left, 1 right, 2 up, 3 down. Styles in
DIRECTIONAL honour it; the others are symmetric (dir only picks an axis or a
start angle). Soft masks are computed on a coarse grid and upscaled, so every
style stays well under 40 ms per 1080p frame.
"""
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

_cache: dict = {}


def _lo(w, h, f):
    """Coordinate grids x, y in 0..1 at 1/f resolution (full 2-D arrays), cached."""
    key = (w, h, f)
    if key not in _cache:
        if len(_cache) > 10:
            _cache.clear()
        lw, lh = max(2, w // f), max(2, h // f)
        x = np.broadcast_to(np.linspace(0, 1, lw, dtype=np.float32)[None, :], (lh, lw))
        y = np.broadcast_to(np.linspace(0, 1, lh, dtype=np.float32)[:, None], (lh, lw))
        _cache[key] = (x, y)
    return _cache[key]


def _io(p):
    return 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2


def _out(p):
    return 1 - (1 - p) ** 3


def _env(p):
    return math.sin(math.pi * min(max(p, 0.0), 1.0))


def _dir(c):
    return int(c.get("dir", 0)) % 4


def _u(x, y, d):
    """Travel coordinate: 0 where the move starts, 1 where it ends."""
    return (1 - x, x, 1 - y, y)[d]


def _v(x, y, d):
    """Coordinate across the direction of travel."""
    return y if d < 2 else x


def _axis(d):
    return 1 if d < 2 else 0


def _sl(axis, lo, hi):
    s = [slice(None)] * 3
    s[axis] = slice(lo, hi)
    return tuple(s)


def _pil(a):
    return a if isinstance(a, Image.Image) else Image.fromarray(a)


def _solid(a, col):
    return Image.new("RGB", (a.shape[1], a.shape[0]), tuple(int(v) for v in col))


def _up(m, size):
    """Float mask (2-D, 0..1) -> 'L' image at full size (bilinear: anti-aliased edges)."""
    img = Image.fromarray((np.clip(m, 0, 1) * 255 + .5).astype(np.uint8))
    return img if img.size == size else img.resize(size, Image.BILINEAR)


def _vec(v, size, ax):
    """1-D float mask along axis `ax` (0 = varies with y, 1 = with x) -> full-size 'L' image."""
    arr = (np.clip(v, 0, 1) * 255 + .5).astype(np.uint8)
    img = Image.fromarray(arr[:, None] if ax == 0 else arr[None, :])
    return img.resize(size, Image.NEAREST)


def _t1(n, d):
    """Travel coordinate (0..1) along the travel axis for each of its n pixels."""
    t = np.linspace(0, 1, n, dtype=np.float32)
    return 1 - t if d % 2 == 0 else t


def _comp(a, b, m):
    """b where the 'L' mask is 255, else a."""
    return np.asarray(Image.composite(_pil(b), _pil(a), m))


def _paint(out, col, m):
    """Solid colour over `out` where the mask is set."""
    return np.asarray(Image.composite(Image.new("RGB", _pil(out).size, tuple(int(v) for v in col)), _pil(out), m))


def _soft(field, q, fe):
    """1 where field is below the moving edge q (0..1 fully), soft over `fe`; exactly 0 at q=0 and 1 at q=1."""
    return np.clip((q * (1 + fe) - field) / fe, 0, 1)


def _scale(img, s, cx=.5, cy=.5):
    if s <= 1.0005:
        return img
    h, w = img.shape[:2]
    bw, bh = w / s, h / s
    x0, y0 = (w - bw) * cx, (h - bh) * cy
    return np.asarray(Image.fromarray(img).resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + bw, y0 + bh)))


def _smear(img, ax, k):
    """Motion blur along an axis: box-average down, bilinear back up."""
    k = int(k)
    if k <= 2:
        return img
    h, w = img.shape[:2]
    size = (max(2, w // k), h) if ax == 1 else (w, max(2, h // k))
    return np.asarray(Image.fromarray(img).resize(size, Image.BOX).resize((w, h), Image.BILINEAR))


def _zoom_blur(img, s, amt, f=4, small=False):
    """Zoom by s with a radial smear of strength amt, computed at 1/f size (small=True: return it at that size)."""
    h, w = img.shape[:2]
    if amt < .02:
        out = _scale(img, s)
        return np.asarray(Image.fromarray(out).resize((w // f, h // f), Image.BILINEAR)) if small else out
    lo = np.asarray(Image.fromarray(img).resize((w // f, h // f), Image.BILINEAR))
    n = int(8 + 30 * amt)
    acc = np.zeros(lo.shape, np.uint16)
    for i in range(n):
        acc += _scale(lo, s * (1 + amt * i / (n - 1)))
    lo = np.asarray(Image.fromarray((acc // n).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.8)))
    return lo if small else np.asarray(Image.fromarray(lo).resize((w, h), Image.BILINEAR))


def _tint(out, ax, edge, side, width, strength, col=(0, 0, 0)):
    """Fade the pixels next to `edge` towards `col` (strongest at the edge); side -1 = before it, +1 = after. In place."""
    n = out.shape[ax]
    lo, hi = (max(0, edge - width), edge) if side < 0 else (edge, min(n, edge + width))
    if hi - lo < 2 or strength <= 0:
        return
    t = np.linspace(0, 1, hi - lo, dtype=np.float32)
    k = (1 - t) if side > 0 else t
    m = (strength * k * k).reshape((1, -1, 1) if ax == 1 else (-1, 1, 1))
    seg = out[_sl(ax, lo, hi)]
    seg[...] = (seg * (1 - m) + np.array(col, np.float32) * m).astype(np.uint8)


def _line(out, ax, pos, th, col):
    n = out.shape[ax]
    lo, hi = max(0, pos), min(n, pos + th)
    if hi > lo:
        out[_sl(ax, lo, hi)] = np.array(col, np.uint8)


def _shift(a, b, q, d):
    """a moves out and b moves in along the direction of travel (rigid, no gap)."""
    ax = _axis(d)
    n = a.shape[ax]
    s = int(round(n * q))
    out = np.empty_like(a)
    if d % 2 == 0:
        out[_sl(ax, 0, n - s)] = a[_sl(ax, s, n)]
        out[_sl(ax, n - s, n)] = b[_sl(ax, 0, s)]
    else:
        out[_sl(ax, s, n)] = a[_sl(ax, 0, n - s)]
        out[_sl(ax, 0, s)] = b[_sl(ax, n - s, n)]
    return out


# ------------------------------------------------------------------ styles ---

def push(a, b, p, c):
    d = _dir(c)
    q = _io(p)
    return _smear(_shift(a, b, q, d), _axis(d), 1 + 14 * (4 * q * (1 - q)) ** 2)


def slide_over(a, b, p, c):
    """b slides over a; a drifts a little way under it and darkens in b's shadow."""
    d = _dir(c); ax = _axis(d); n = a.shape[ax]
    s = int(n * _out(p)); drift = int(s * .22); edge_w = int(n * .16)
    out = np.empty_like(a)
    if d % 2 == 0:
        out[_sl(ax, 0, n - s)] = a[_sl(ax, drift, drift + n - s)]
        out[_sl(ax, n - s, n)] = b[_sl(ax, 0, s)]
        _tint(out, ax, n - s, -1, edge_w, .6 * min(1, s / (n * .05)))
    else:
        out[_sl(ax, s, n)] = a[_sl(ax, s - drift, n - drift)]
        out[_sl(ax, 0, s)] = b[_sl(ax, n - s, n)]
        _tint(out, ax, s, 1, edge_w, .6 * min(1, s / (n * .05)))
    return out


def reveal_under(a, b, p, c):
    """a is pulled away; b settles from a slight zoom underneath, shaded by a's edge, with an accent hairline."""
    d = _dir(c); ax = _axis(d); n = a.shape[ax]; q = _io(p); s = int(n * q)
    out = np.array(_scale(b, 1 + .1 * (1 - q)))
    th = max(2, n // 360)
    if d % 2 == 0:
        out[_sl(ax, 0, n - s)] = a[_sl(ax, s, n)]
        if 0 < s < n:
            _tint(out, ax, n - s, 1, int(n * .12), .55)
            _line(out, ax, n - s, th, c["accent"])
    else:
        out[_sl(ax, s, n)] = a[_sl(ax, 0, n - s)]
        if 0 < s < n:
            _tint(out, ax, s, -1, int(n * .12), .55)
            _line(out, ax, s - th, th, c["accent"])
    return out


def page_slide(a, b, p, c):
    """Both shots become rounded pages that slide past each other at different speeds over a dimmed blur of the pair."""
    h, w = a.shape[:2]; d = _dir(c); ax = _axis(d); L = (h, w)[ax]
    env = _env(p); sc = 1 - .1 * env
    pw, ph = max(2, int(w * sc)), max(2, int(h * sc))
    Lp = (ph, pw)[ax]; gap = L * .045
    qa, qb = _io(min(1, p * 1.14)), _io(max(0, (p - .14) / .86))
    sg = -1 if d % 2 == 0 else 1
    off_a, off_b = sg * qa * (Lp + gap), -sg * (1 - qb) * (Lp + gap)
    small = (max(2, w // 16), max(2, h // 16))
    bg = Image.blend(Image.fromarray(a).resize(small, Image.BILINEAR), Image.fromarray(b).resize(small, Image.BILINEAR), _io(p))
    bg = bg.resize((w, h), Image.BILINEAR)
    bg = Image.blend(bg, Image.new("RGB", (w, h), (0, 0, 0)), .55 * env)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=int(min(w, h) * .035 * env), fill=255)
    for img, off in ((a, off_a), (b, off_b)):
        page = Image.fromarray(img).resize((pw, ph), Image.BILINEAR) if (pw, ph) != (w, h) else Image.fromarray(img)
        x0, y0 = (w - pw) // 2, (h - ph) // 2
        if ax == 1:
            x0 += int(off)
        else:
            y0 += int(off)
        bg.paste(page, (x0, y0), mask)
    return np.asarray(bg)


def zoom_through(a, b, p, c):
    """Dolly into a through a radial blur and out of the other side into b."""
    q = _io(p)
    sa, sb = 1 + .8 * q ** 1.6, 1 + .8 * (1 - q) ** 1.6
    amt = .22 * _env(q) ** 1.3
    wgt = min(1, max(0, (q - .38) / .24)); wgt = wgt * wgt * (3 - 2 * wgt)
    h, w = a.shape[:2]
    if wgt <= 0:
        return _zoom_blur(a, sa, amt)
    if wgt >= 1:
        return _zoom_blur(b, sb, amt)
    mix = Image.blend(Image.fromarray(_zoom_blur(a, sa, amt, small=True)), Image.fromarray(_zoom_blur(b, sb, amt, small=True)), wgt)
    return np.asarray(mix.resize((w, h), Image.BILINEAR))


def zoom_blur_punch(a, b, p, c):
    """Fast punch into a, an accent flash on the cut, b snapping back out of a zoom blur."""
    if p < .5:
        k = p / .5
        out = _zoom_blur(a, 1 + 1.1 * k ** 2.4, .3 * k ** 1.5)
    else:
        k = (p - .5) / .5
        out = _zoom_blur(b, 1 + .4 * (1 - k) ** 2.2, .3 * (1 - k) ** 2.2)
    fl = max(0.0, 1 - abs(p - .5) / .13) ** 1.6 * .92
    return np.asarray(Image.blend(Image.fromarray(out), Image.new("RGB", (a.shape[1], a.shape[0]), tuple(c["accent"])), fl)) if fl > 0 else out


def zoom_cross(a, b, p, c):
    q = _io(p)
    return np.asarray(Image.blend(Image.fromarray(_scale(a, 1 + .12 * q)), Image.fromarray(_scale(b, 1.3 - .3 * q)), q))


def shutter(a, b, p, c):
    """Hard mechanical slats that snap open one after another along the direction of travel."""
    h, w = a.shape[:2]; d = _dir(c); ax = _axis(d); n = (h, w)[ax]
    N = 8 if n > 1200 else 6
    t = _t1(n, d); i = np.floor(t * N * .99999); f = (t * N) % 1
    qi = np.clip(1.5 * _io(p) - .5 * i / (N - 1), 0, 1)
    return _comp(a, b, _vec((f < qi).astype(np.float32), (w, h), ax))


def split(a, b, p, c):
    """a opens like double doors; b settles from a slight zoom behind, shaded by the door edges."""
    h, w = a.shape[:2]; q = _io(p); ax = 0 if _dir(c) % 2 == 0 else 1; n = (h, w)[ax]
    s = int(n / 2 * q); out = np.array(_scale(b, 1 + .08 * (1 - q)))
    half = n // 2
    out[_sl(ax, 0, half - s)] = a[_sl(ax, s, half)]
    out[_sl(ax, half + s, n)] = a[_sl(ax, half, n - s)]
    if 0 < s:
        wd = int(n * .1)
        _tint(out, ax, half - s, 1, wd, .55)
        _tint(out, ax, half + s, -1, wd, .55)
    return out


_SHAPE_CORNER = {}


def _shape_field(shape, w, h, f):
    """Distance-like field for a centred theme shape, normalised so 1.0 just covers the frame."""
    x, y = _lo(w, h, f); ar = w / h
    dx, dy = (x - .5) * ar, y - .5
    if shape == "circle":
        g, cn = np.sqrt(dx * dx + dy * dy), math.hypot(ar / 2, .5)
    elif shape == "diamond":
        g, cn = np.abs(dx) + np.abs(dy), ar / 2 + .5
    elif shape == "hex":
        g, cn = np.maximum(np.abs(dx) * .866 + np.abs(dy) * .5, np.abs(dy)), max(ar / 2 * .866 + .25, .5)
    else:
        g, cn = np.maximum(np.abs(dx), np.abs(dy)), max(ar / 2, .5)
    return g / cn


def _iris(a, b, p, c, close):
    h, w = a.shape[:2]; q = _io(p); shape = c.get("shape", "circle"); size = (w, h)
    if shape == "bars":
        t = np.linspace(0, 1, w, dtype=np.float32)
        m = _vec(((t * 14) % 1 < (1 - q if close else q)).astype(np.float32), size, 1)
        return _comp(b, a, m) if close else _comp(a, b, m)
    fe = .05
    if shape == "slash":
        x, y = _lo(w, h, 2); f = (x + y * .35) / 1.35
        m = _soft(f, q, fe)
        return _comp(a, b, _up(m, size))
    f = _shape_field(shape, w, h, 2)
    m = _soft(f, 1 - q, fe) if close else _soft(f, q, fe)
    if close:
        out = _comp(b, _scale(a, 1 + .06 * q), _up(m, size))
    else:
        out = _comp(a, _scale(b, 1 + .1 * (1 - q)), _up(m, size))
    edge = (1 - q if close else q) * (1 + fe) - fe / 2
    r = np.clip(1 - np.abs(f - edge) / .004, 0, 1) * min(1, q * 12, (1 - q) * 12)
    return _paint(out, c["accent"], _up(r, size))


def mask_reveal(a, b, p, c):
    """The theme's shape opens onto b, with a thin accent ring on its edge."""
    return _iris(a, b, p, c, False)


def iris_close(a, b, p, c):
    """a closes down into the theme's shape and goes out like an aperture."""
    return _iris(a, b, p, c, True)


def block_wipe(a, b, p, c):
    """A grid of tiles flips a -> accent -> b along the direction of travel."""
    h, w = a.shape[:2]; d = _dir(c); q = _io(p)
    cell = max(w, h) / 17; nx, ny = max(2, round(w / cell)), max(2, round(h / cell))
    x = ((np.arange(nx, dtype=np.float32) + .5) / nx)[None, :].repeat(ny, 0)
    y = ((np.arange(ny, dtype=np.float32) + .5) / ny)[:, None].repeat(nx, 1)
    order = _u(x, y, d) * .8 + _v(x, y, d) * .2
    s = q * 1.9 - order * .9
    to_b = Image.fromarray(((s >= .1) * 255).astype(np.uint8)).resize((w, h), Image.NEAREST)
    flash = Image.fromarray((((s > 0) & (s < .1)) * 255).astype(np.uint8)).resize((w, h), Image.NEAREST)
    return _paint(_comp(a, b, to_b), c["accent"], flash)


def pixelate(a, b, p, c):
    h, w = a.shape[:2]; q = _io(p)
    src = a if q < .5 else b
    k = max(1, min(80, 1 + int(90 * _env(q) ** 1.4)))
    if k == 1:
        return src
    small = Image.fromarray(src).resize((max(2, w // k), max(2, h // k)), Image.BILINEAR if k < 3 else Image.BOX)
    return np.asarray(small.resize((w, h), Image.NEAREST))


def glitch(a, b, p, c):
    """Torn slices, swapped blocks, colour split and scanlines that peak mid-transition."""
    h, w = a.shape[:2]; rnd = np.random.RandomState(c.get("seed", 0) + int(p * 30)); env = _env(p)
    src, other = (a, b) if p < .5 + .08 * rnd.rand() else (b, a)
    if env < .08:
        return src
    out = src.copy()
    for _ in range(int(3 + 18 * env)):
        y0 = rnd.randint(0, h - 4); hh = rnd.randint(4, max(5, h // 12)); dx = rnd.randint(-w // 8, w // 8)
        out[y0:y0 + hh] = np.roll(src[y0:y0 + hh], dx, axis=1)
    for _ in range(int(6 * env)):
        bw, bh = rnd.randint(w // 14, w // 4), rnd.randint(h // 30, h // 8)
        x0, y0 = rnd.randint(0, w - bw), rnd.randint(0, h - bh)
        out[y0:y0 + bh, x0:x0 + bw] = np.roll(other[y0:y0 + bh, x0:x0 + bw], rnd.randint(-40, 40), axis=1)
    s = int(w * .014 * env)
    if s:
        out[..., 0] = np.roll(out[..., 0], s, axis=1); out[..., 2] = np.roll(out[..., 2], -s, axis=1)
    out[::3] = (out[::3].astype(np.uint16) * int(256 - 56 * env) >> 8).astype(np.uint8)
    return out


def whip_blur(a, b, p, c):
    """A fast camera whip: both shots streak along the direction of travel."""
    d = _dir(c); q = _io(_io(p) * .5 + p * .5)
    return _smear(_shift(a, b, q, d), _axis(d), 2 + int(90 * _env(q) ** 1.5))


def ink_sweep(a, b, p, c):
    """An accent slab leads a slanted wipe along the direction of travel."""
    h, w = a.shape[:2]; d = _dir(c); q = _io(p); size = (w, h)
    x, y = _lo(w, h, 2)
    f = _u(x, y, d) * .85 + _v(x, y, d) * .3
    f = f / 1.15
    lead, trail = q * 1.14, q * 1.14 - .14
    out = _comp(a, b, _up((f <= trail).astype(np.float32), size))
    return _paint(out, c["accent"], _up(((f > trail) & (f < lead)).astype(np.float32), size))


def luma_wipe(a, b, p, c):
    """A wipe keyed on the incoming shot's own brightness: its light parts appear first, then the rest floods in."""
    h, w = a.shape[:2]; d = _dir(c); q = _io(p); f = 4
    x, y = _lo(w, h, f)
    lum = Image.fromarray(b).resize((x.shape[1], x.shape[0]), Image.BOX).convert("L").filter(ImageFilter.GaussianBlur(1.5))
    lum = np.asarray(lum, np.float32) / 255
    field = _u(x, y, d) * .6 + (1 - lum) * .4
    return _comp(a, b, _up(_soft(field, q, .22), (w, h)))


def venetian(a, b, p, c):
    """Soft-edged slats that turn over one after another, each shaded as it rotates."""
    h, w = a.shape[:2]; d = _dir(c); ax = _axis(d); n = (h, w)[ax]; q = _io(p)
    N = 10 if n > 1200 else 7; fe = .14
    t = _t1(n, d); i = np.floor(t * N * .99999); f = (t * N) % 1
    qi = np.clip(q * 1.7 - .7 * i / (N - 1), 0, 1)
    m = np.clip((qi * (1 + fe) - f) / fe, 0, 1)
    out = _comp(a, b, _vec(m, (w, h), ax))
    e = qi * (1 + fe) - fe / 2
    shade = np.clip(1 - np.abs(f - e) / .3, 0, 1) * .6 * np.minimum(1, np.minimum(qi * 8, (1 - qi) * 8))
    return _paint(out, (0, 0, 0), _vec(shade, (w, h), ax))


def radial_wipe(a, b, p, c):
    """A radar-style clock wipe with an accent hand on its leading edge."""
    h, w = a.shape[:2]; d = _dir(c); q = _io(p); x, y = _lo(w, h, 2); fe = .03
    dx, dy = (x - .5) * w / h, y - .5
    ang = np.arctan2(dx, -dy)
    if d % 2:
        ang = -ang
    frac = ((ang + d * math.pi / 2) % (2 * math.pi)) / (2 * math.pi)
    out = _comp(a, b, _up(_soft(frac, q, fe), (w, h)))
    edge = q * (1 + fe) - fe / 2
    dist = np.abs(frac - edge) * 2 * math.pi * np.sqrt(dx * dx + dy * dy) * h
    line = np.clip(1 - dist / 3.5, 0, 1) * min(1, q * 20, (1 - q) * 20)
    return _paint(out, c["accent"], _up(line, (w, h)))


def bars_stagger(a, b, p, c):
    """Bars grow across the frame in a staggered ripple, alternating from opposite ends, each capped in accent."""
    h, w = a.shape[:2]; d = _dir(c); ax = _axis(d); q = _io(p)
    per = (h, w)[1 - ax]; N = 12 if per > 1200 else 9
    pos = np.arange(per, dtype=np.float32) / per
    i = np.floor(pos * N * .99999)
    qi = np.clip(q * 1.7 - (i / (N - 1)) * .7, 0, 1)
    n = (h, w)[ax]
    t = _t1(n, d)
    start = np.where(i % 2 == 0, 0, 1).astype(np.float32)
    # bar i covers travel positions < qi (from the start side) or > 1 - qi (from the far side)
    bar = (t[:, None] < qi[None, :]) if ax == 0 else (t[None, :] < qi[:, None])
    far = (t[:, None] > 1 - qi[None, :]) if ax == 0 else (t[None, :] > 1 - qi[:, None])
    odd = (start[None, :] if ax == 0 else start[:, None]) > 0
    m = np.where(odd, far, bar)
    th = max(2, n // 270)
    cap_l = (t[:, None] < qi[None, :] + th / n) if ax == 0 else (t[None, :] < qi[:, None] + th / n)
    cap_r = (t[:, None] > 1 - qi[None, :] - th / n) if ax == 0 else (t[None, :] > 1 - qi[:, None] - th / n)
    cap = np.where(odd, cap_r, cap_l) & ~m & (qi[None, :] > 0 if ax == 0 else qi[:, None] > 0)
    out = np.where(m[..., None], b, a)
    out[cap] = np.array(c["accent"], np.uint8)
    return out


def rgb_split(a, b, p, c):
    """Crossfade whose red and blue channels slide apart and back together."""
    d = _dir(c); q = _io(p); s = int(a.shape[1 if d < 2 else 0] * .035 * _env(q))
    base = np.array(Image.blend(Image.fromarray(_scale(a, 1 + .03 * q)), Image.fromarray(_scale(b, 1.03 - .03 * q)), q))
    if s:
        ax = _axis(d)
        base[..., 0] = np.roll(base[..., 0], s, axis=ax)
        base[..., 2] = np.roll(base[..., 2], -s, axis=ax)
    return base


def ripple(a, b, p, c):
    """Both shots wobble in horizontal waves while they cross-dissolve, zoomed so the waves never expose an edge."""
    h, w = a.shape[:2]; q = _io(p); env = _env(q)
    amp, mx = w * .03 * env, w * .045 * env
    my = mx * h / w; bands = 72; hb = h / bands
    mesh = []
    for i in range(bands):
        y0, y1 = int(i * hb), int((i + 1) * hb) if i < bands - 1 else h
        dx = amp * math.sin((i + .5) / bands * 14 + q * 9)
        sy0, sy1 = my + y0 * (h - 2 * my) / h, my + y1 * (h - 2 * my) / h
        mesh.append(((0, y0, w, y1), (mx + dx, sy0, mx + dx, sy1, w - mx + dx, sy1, w - mx + dx, sy0)))
    ra, rb = (Image.fromarray(im).transform((w, h), Image.MESH, mesh, Image.BILINEAR) for im in (a, b))
    return np.asarray(Image.blend(ra, rb, q))


def scan_line(a, b, p, c):
    """A bright accent scan line sweeps across, leaving b behind it; a glows ahead of the line."""
    d = _dir(c); ax = _axis(d); n = a.shape[ax]; q = _io(p); pos = int(n * q); th = max(3, n // 300)
    out = a.copy()
    if d % 2 == 0:
        out[_sl(ax, n - pos, n)] = b[_sl(ax, n - pos, n)]
        if 0 < pos < n:
            _tint(out, ax, n - pos, -1, int(n * .08), .45, c["accent"])
            _line(out, ax, n - pos - th // 2, th, c["accent"])
    else:
        out[_sl(ax, 0, pos)] = b[_sl(ax, 0, pos)]
        if 0 < pos < n:
            _tint(out, ax, pos, 1, int(n * .08), .45, c["accent"])
            _line(out, ax, pos - th // 2, th, c["accent"])
    return out


def _noise(w, h, seed):
    key = ("noise", w, h, seed)
    if key not in _cache:
        rnd = np.random.RandomState(seed)
        f = 8
        lw, lh = max(2, w // f), max(2, h // f)
        n = np.zeros((lh, lw), np.float32)
        for scale, wgt in ((2, .35), (6, .65)):
            g = rnd.rand(max(2, lh // scale // 2), max(2, lw // scale // 2)).astype(np.float32)
            n += wgt * np.asarray(Image.fromarray(g).resize((lw, lh), Image.BICUBIC), np.float32)
        n = (n - n.min()) / max(float(n.max() - n.min()), 1e-6)
        if len(_cache) > 10:
            _cache.clear()
        _cache[key] = n
    return _cache[key]


def dissolve(a, b, p, c):
    """An organic noise dissolve: soft cloudy patches of b grow through a."""
    h, w = a.shape[:2]; n = _noise(w, h, c.get("seed", 0) % 997)
    return _comp(a, b, _up(_soft(n, _io(p), .35), (w, h)))


def stripe_wipe(a, b, p, c):
    h, w = a.shape[:2]; d = _dir(c); x, y = _lo(w, h, 2); q = _io(p)
    f = _u(x, y, d) * .75 + _v(x, y, d) * .25
    band = (f * 9) % 1
    lead = q * 1.5 - .25
    m = (((band < .5) & (f < lead)) | (f < lead - .25)).astype(np.float32)
    return _comp(a, b, _up(m, (w, h)))


def dip_flash(a, b, p, c):
    """a cuts to b under a brief burst of the accent colour."""
    q = _io(p); k = _env(q)
    base = b if q > .5 else a
    return np.asarray(Image.blend(Image.fromarray(base), _solid(a, c["accent"]), min(.96, k ** 2.2 * 1.05)))


def light_leak(a, b, p, c):
    """A warm light leak in the accent colour sweeps through while the shots cross-dissolve underneath."""
    h, w = a.shape[:2]; d = _dir(c); f = 8; x, y = _lo(w, h, f); env = _env(p)
    u, v = _u(x, y, d), _v(x, y, d)
    Lu, Lv = (w, h) if d < 2 else (h, w)
    sweep = -.25 + 1.5 * _io(p)
    leak = np.zeros(x.shape, np.float32)
    for off, wid, cross, amp in ((0, .2, .5, .9), (-.28, .26, .22, .6), (.2, .14, .85, .5)):
        g = np.exp(-(((u - (sweep + off)) / wid) ** 2 + ((v - cross) * Lv / (wid * Lu * 2.2)) ** 2))
        leak += amp * g
    leak = np.clip(leak, 0, 1.0) * env ** 1.1
    col = np.array(c["accent"], np.float32) / 255
    hot = np.clip(col * .85 + .3, 0, 1)
    rgb = leak[..., None] * (col * (1 - np.clip(leak, 0, 1))[..., None] + hot * np.clip(leak, 0, 1)[..., None]) * 255
    leak_img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
    k = min(1, max(0, (p - .3) / .4)); k = k * k * (3 - 2 * k)
    base = Image.blend(Image.fromarray(a), Image.fromarray(b), k)
    return np.asarray(ImageChops.screen(base, leak_img))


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
        out = np.asarray(Image.blend(Image.fromarray(out), Image.fromarray(b), _out(k2)))
    return out


STYLES = {
    "push": push, "slide_over": slide_over, "reveal_under": reveal_under, "zoom_through": zoom_through,
    "zoom_cross": zoom_cross, "shutter": shutter, "split": split, "mask_reveal": mask_reveal,
    "block_wipe": block_wipe, "pixelate": pixelate, "glitch": glitch, "whip_blur": whip_blur,
    "ink_sweep": ink_sweep, "dip_flash": dip_flash, "radial_wipe": radial_wipe, "bars_stagger": bars_stagger,
    "rgb_split": rgb_split, "ripple": ripple, "scan_line": scan_line, "dissolve": dissolve,
    "stripe_wipe": stripe_wipe, "card_lift": card_lift,
    "luma_wipe": luma_wipe, "venetian": venetian, "page_slide": page_slide, "zoom_blur_punch": zoom_blur_punch,
    "light_leak": light_leak, "iris_close": iris_close,
}
NAMES = list(STYLES)
# styles whose incoming shot clearly enters from `dir` (centroid of b at mid-point sits on that side)
DIRECTIONAL = {"push", "slide_over", "reveal_under", "page_slide", "whip_blur", "shutter", "block_wipe", "ink_sweep",
               "luma_wipe", "venetian", "scan_line", "stripe_wipe"}


def blend(style, a, b, p, ctx):
    """a, b: PIL images or arrays (same size); returns a PIL image."""
    aa = np.asarray(a.convert("RGB")) if hasattr(a, "convert") else a
    bb = np.asarray(b.convert("RGB")) if hasattr(b, "convert") else b
    p = min(max(p, 0.0), 1.0)
    if p <= 0:
        return Image.fromarray(np.ascontiguousarray(aa))
    if p >= 1:
        return Image.fromarray(np.ascontiguousarray(bb))
    return Image.fromarray(np.ascontiguousarray(STYLES[style](aa, bb, p, ctx)))
