"""Design system + a tiny scaled drawing canvas. All layout is in 1920x1080 design
coordinates; Canvas multiplies by k = width/1920 so --draft is free."""
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"

BG = (16, 18, 21)
WHITE = (237, 235, 230)
ACCENT = (200, 240, 49)
RED = (255, 77, 61)
GREY = (138, 143, 152)
DIM = (46, 50, 57)       # rules, tracks, dormant elements
PANEL = (25, 28, 32)
M = 150                  # left margin (design px)
DW, DH = 1920, 1080


def mix(c1, c2, a):
    """a=1 -> c1, a=0 -> c2"""
    return tuple(int(round(c1[i] * a + c2[i] * (1 - a))) for i in range(3))


# ------------------------------------------------------------------ easing --
def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def prog(t, t0, d):
    return clamp((t - t0) / d) if d > 0 else (1.0 if t >= t0 else 0.0)


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_in(x):
    return x ** 3


def ease_io(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_back(x, s=1.3):
    x = x - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def A(t, t0, d=0.6):
    """eased 0..1 appear progress starting at t0"""
    return ease_out(prog(t, t0, d))


# ------------------------------------------------------------------- fonts --
@lru_cache(maxsize=512)
def _font(kind, px, weight):
    px = max(4, int(round(px)))
    if kind == "num":
        return ImageFont.truetype(str(FONT_DIR / "BarlowCondensed-Black.ttf"), px)
    if kind == "mono":
        f = ImageFont.truetype(str(FONT_DIR / "JetBrainsMono.ttf"), px)
        try:
            f.set_variation_by_axes([700 if weight and weight >= 700 else 400])
        except Exception:
            pass
        return f
    f = ImageFont.truetype(str(FONT_DIR / "Archivo.ttf"), px)
    try:
        f.set_variation_by_axes([weight or 500, 100])
    except Exception:
        pass
    return f


class Canvas:
    def __init__(self, W=DW, H=DH, bg=BG):
        self.W, self.H = int(W), int(H)
        self.k = self.W / DW
        self.im = Image.new("RGB", (self.W, self.H), bg)
        self.d = ImageDraw.Draw(self.im)
        self.ox = self.oy = 0.0

    # ---- helpers
    def px(self, v):
        return int(round(v * self.k))

    def X(self, x):
        return (x + self.ox) * self.k

    def Y(self, y):
        return (y + self.oy) * self.k

    def font(self, kind, size, weight=None):
        return _font(kind, size * self.k, weight)

    # ---- text
    def measure(self, s, kind="text", size=48, weight=None, tracking=0):
        f = self.font(kind, size, weight)
        if tracking:
            w = sum(f.getlength(c) for c in s) + tracking * self.k * max(0, len(s) - 1)
        else:
            w = f.getlength(s)
        return w / self.k

    def fit_size(self, s, kind, size, maxw, weight=None, tracking=0, min_size=20):
        while size > min_size and self.measure(s, kind, size, weight, tracking) > maxw:
            size -= 2
        return size

    def wrap(self, s, kind, size, maxw, weight=None):
        lines, cur = [], ""
        for word in s.split():
            test = (cur + " " + word).strip()
            if cur and self.measure(test, kind, size, weight) > maxw:
                lines.append(cur)
                cur = word
            else:
                cur = test
        if cur:
            lines.append(cur)
        return lines

    def wrap_balanced(self, s, kind, size, maxw, weight=None):
        """same line count as wrap(), but narrowed so the last line is not an orphan"""
        lines = self.wrap(s, kind, size, maxw, weight)
        if len(lines) < 2:
            return lines
        lo, hi = maxw * 0.45, maxw
        for _ in range(12):
            mid = (lo + hi) / 2
            if len(self.wrap(s, kind, size, mid, weight)) <= len(lines):
                hi = mid
            else:
                lo = mid
        return self.wrap(s, kind, size, hi + 2, weight)

    def text(self, x, y, s, kind="text", size=48, color=WHITE, alpha=1.0, anchor="ls",
             weight=None, tracking=0, maxw=None, rise=0.0):
        """Draw text. y is the baseline for anchors ending in 's'. rise>0 slides the text
        up from below, clipped to its own line box. Returns (width, size_used) in design px."""
        if alpha <= 0.01 or not s:
            return 0, size
        if maxw:
            size = self.fit_size(s, kind, size, maxw, weight, tracking)
        f = self.font(kind, size, weight)
        w = self.measure(s, kind, size, weight, tracking) * self.k
        h_anchor, v_anchor = anchor[0], anchor[1]
        px = self.X(x) - (w / 2 if h_anchor == "m" else w if h_anchor == "r" else 0)
        py = self.Y(y)
        pil_anchor = "l" + v_anchor
        if alpha >= 0.99 and rise <= 0:
            self._put(self.d, px, py, s, f, color, pil_anchor, tracking)
            return w / self.k, size
        l, t, r, b = f.getbbox(s, anchor=pil_anchor)
        pad = 3
        mw, mh = int(max(r - l, w) + 2 * pad), int(b - t + 2 * pad)
        mask = Image.new("L", (mw, mh), 0)
        md = ImageDraw.Draw(mask)
        self._put(md, -l + pad, -t + pad + rise * self.k, s, f, 255, pil_anchor, tracking)
        a = clamp(alpha)
        if a < 0.99:
            mask = mask.point([int(i * a) for i in range(256)])
        self.im.paste(color, (int(round(px + l - pad)), int(round(py + t - pad))), mask)
        return w / self.k, size

    def _put(self, draw, px, py, s, f, fill, pil_anchor, tracking):
        if not tracking:
            draw.text((px, py), s, font=f, fill=fill, anchor=pil_anchor)
            return
        cx = px
        for c in s:
            draw.text((cx, py), c, font=f, fill=fill, anchor=pil_anchor)
            cx += f.getlength(c) + tracking * self.k

    # ---- boxes / lines (axis aligned, crisp)
    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=2, alpha=1.0):
        if alpha <= 0.01:
            return
        X0, Y0, X1, Y1 = (int(round(self.X(x0))), int(round(self.Y(y0))),
                          int(round(self.X(x1))), int(round(self.Y(y1))))
        if X1 <= X0 or Y1 <= Y0:
            return
        if alpha >= 0.99:
            self.d.rectangle([X0, Y0, X1 - 1, Y1 - 1], fill=fill, outline=outline,
                             width=max(1, self.px(width)))
            return
        if fill is not None:
            self.im.paste(fill, (X0, Y0, X1, Y1), Image.new("L", (X1 - X0, Y1 - Y0), int(255 * alpha)))
        if outline is not None:
            w = max(1, self.px(width))
            for bx in ((X0, Y0, X1, Y0 + w), (X0, Y1 - w, X1, Y1), (X0, Y0, X0 + w, Y1), (X1 - w, Y0, X1, Y1)):
                self.im.paste(outline, bx, Image.new("L", (bx[2] - bx[0], bx[3] - bx[1]), int(255 * alpha)))

    def hline(self, x0, x1, y, color=DIM, width=2, alpha=1.0):
        self.rect(x0, y - width / 2, x1, y + width / 2, fill=color, alpha=alpha)

    def vline(self, x, y0, y1, color=DIM, width=2, alpha=1.0):
        self.rect(x - width / 2, y0, x + width / 2, y1, fill=color, alpha=alpha)

    # ---- antialiased shapes via supersampled masks
    def aa(self, bbox, fn, color, alpha=1.0, ss=3):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = bbox
        X0, Y0 = int(math.floor(self.X(x0))) - 1, int(math.floor(self.Y(y0))) - 1
        X1, Y1 = int(math.ceil(self.X(x1))) + 1, int(math.ceil(self.Y(y1))) + 1
        w, h = X1 - X0, Y1 - Y0
        if w <= 0 or h <= 0 or X1 < 0 or Y1 < 0 or X0 > self.W or Y0 > self.H:
            return
        mask = Image.new("L", (w * ss, h * ss), 0)
        md = ImageDraw.Draw(mask)
        S = self.k * ss

        def P(px_, py_):
            return ((px_ + self.ox) * self.k - X0) * ss, ((py_ + self.oy) * self.k - Y0) * ss

        fn(md, P, S)
        mask = mask.resize((w, h), Image.BOX)
        if alpha < 0.99:
            mask = mask.point([int(i * alpha) for i in range(256)])
        self.im.paste(color, (X0, Y0), mask)

    def circle(self, cx, cy, r, color, alpha=1.0):
        def fn(d, P, S):
            x, y = P(cx, cy)
            d.ellipse([x - r * S, y - r * S, x + r * S, y + r * S], fill=255)
        self.aa((cx - r, cy - r, cx + r, cy + r), fn, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=1.0, frac=1.0, start=-90):
        """ring of outer radius r; frac<1 draws an arc clockwise from `start` degrees"""
        def fn(d, P, S):
            x, y = P(cx, cy)
            box = [x - r * S, y - r * S, x + r * S, y + r * S]
            if frac >= 0.999:
                d.ellipse(box, fill=255)
            else:
                d.pieslice(box, start, start + 360 * frac, fill=255)
            ri = (r - width) * S
            d.ellipse([x - ri, y - ri, x + ri, y + ri], fill=0)
        self.aa((cx - r, cy - r, cx + r, cy + r), fn, color, alpha)

    def line(self, x0, y0, x1, y1, color, width=4, alpha=1.0):
        pad = width
        def fn(d, P, S):
            d.line([P(x0, y0), P(x1, y1)], fill=255, width=max(1, int(width * S)))
        self.aa((min(x0, x1) - pad, min(y0, y1) - pad, max(x0, x1) + pad, max(y0, y1) + pad), fn, color, alpha)

    def polyline(self, pts, color, width=6, alpha=1.0):
        if len(pts) < 2:
            return
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        pad = width
        def fn(d, P, S):
            q = [P(*p) for p in pts]
            d.line(q, fill=255, width=max(1, int(width * S)), joint="curve")
            r = width * S / 2
            for a, b in (q[0], q[-1]):
                d.ellipse([a - r, b - r, a + r, b + r], fill=255)
        self.aa((min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad), fn, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        def fn(d, P, S):
            d.polygon([P(*p) for p in pts], fill=255)
        self.aa((min(xs), min(ys), max(xs), max(ys)), fn, color, alpha)

    def figure(self, cx, top, h, color, alpha=1.0):
        """simple person glyph: round head + rounded shoulders"""
        hr = h * 0.2
        def fn(d, P, S):
            x, y = P(cx, top + hr)
            d.ellipse([x - hr * S, y - hr * S, x + hr * S, y + hr * S], fill=255)
            bx0, by0 = P(cx - h * 0.34, top + hr * 2.35)
            bx1, by1 = P(cx + h * 0.34, top + h)
            d.rounded_rectangle([bx0, by0, bx1, by1], radius=h * 0.2 * S, fill=255)
        self.aa((cx - h * 0.4, top, cx + h * 0.4, top + h), fn, color, alpha)

    def to_array(self):
        return np.asarray(self.im)


# -------------------------------------------------------------- film layer --
class Film:
    """grain + slowly moving vignette applied to the final frame (numpy)."""

    def __init__(self, W, H, seed=7):
        self.W, self.H = W, H
        rng = np.random.default_rng(seed)
        self.noise = (rng.standard_normal((H + 64, W + 64)).astype(np.float32) * 2.4)[..., None]
        Hb, Wb = int(H * 1.25), int(W * 1.25)
        yy, xx = np.mgrid[0:Hb, 0:Wb].astype(np.float32)
        r = np.sqrt(((xx - Wb / 2) / (Wb / 2)) ** 2 + ((yy - Hb / 2) / (Hb / 2)) ** 2)
        self.vig = (1.0 - 0.26 * np.clip((r - 0.35) / 0.95, 0, 1) ** 1.6)[..., None].astype(np.float32)
        self.Hb, self.Wb = Hb, Wb

    def apply(self, frame, t, idx, vignette=True, grain=True):
        f = frame.astype(np.float32)
        if vignette:
            ox = int((self.Wb - self.W) / 2 * (1 + 0.5 * math.sin(t * 0.21)))
            oy = int((self.Hb - self.H) / 2 * (1 + 0.5 * math.cos(t * 0.17)))
            f *= self.vig[oy:oy + self.H, ox:ox + self.W]
        if grain:
            rng = np.random.default_rng(idx * 7919 + 13)
            nx, ny = int(rng.integers(0, 64)), int(rng.integers(0, 64))
            f += self.noise[ny:ny + self.H, nx:nx + self.W]
        return np.clip(f, 0, 255).astype(np.uint8)
