"""
Motion graphics, drawn frame by frame with Pillow and piped to ffmpeg:

  table_frames    spec / price comparison table; rows slide in one by one
  stat_frames     a big number that counts up, with a label
  title_frames    chapter title card
  overlay_png     static on-screen labels: CONFIRMED / REPORTED / RUMOR
                  badge with its source, CONCEPT RENDER tag, image credit

Everything is original artwork, so none of it can draw a copyright claim.
All functions take (width, height) so the same graphics render 16:9 for the
long-form video and 9:16 for Shorts.
"""
import math
import os
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FPS = 30
FONT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts")

BG_TOP = (10, 12, 20)
BG_BOTTOM = (22, 26, 44)
ACCENT = (64, 156, 255)       # electric blue
ACCENT_2 = (0, 229, 196)      # teal highlight
TEXT = (245, 247, 255)
MUTED = (150, 160, 190)
ROW_A = (28, 33, 54)
ROW_B = (22, 26, 44)
STATUS_COLORS = {
    "confirmed": (34, 197, 94),
    "reported": (250, 176, 5),
    "rumor": (239, 68, 68),
}


@lru_cache(maxsize=None)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONT_DIR, f"Inter-{weight}.ttf"), size)


def ease_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


@lru_cache(maxsize=8)
def background(w: int, h: int) -> Image.Image:
    """Dark vertical gradient with a faint grid and a soft accent glow."""
    img = Image.new("RGB", (w, h), BG_TOP)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    step = max(w, h) // 24
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(grid)
    for x in range(0, w, step):
        g.line([(x, 0), (x, h)], fill=(255, 255, 255, 10))
    for y in range(0, h, step):
        g.line([(0, y), (w, y)], fill=(255, 255, 255, 10))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([w * 0.55, -h * 0.4, w * 1.3, h * 0.6], fill=ACCENT + (60,))
    glow = glow.filter(ImageFilter.GaussianBlur(max(w, h) // 8))
    img = Image.alpha_composite(img.convert("RGBA"), grid)
    return Image.alpha_composite(img, glow).convert("RGB")


def _fit(text: str, weight: str, size: int, max_w: int, min_size: int = 18) -> ImageFont.FreeTypeFont:
    while size > min_size and font(weight, size).getlength(text) > max_w:
        size -= 2
    return font(weight, size)


def _alpha_text(base: Image.Image, xy, text, fnt, fill, alpha: float, anchor="la"):
    if alpha <= 0:
        return
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, text, font=fnt, fill=fill + (int(255 * min(alpha, 1)),), anchor=anchor)
    base.alpha_composite(layer)


def _fade(t: float, duration: float, out: float = 0.35) -> float:
    return min(1.0, max(0.0, (duration - t) / out))


# ------------------------------------------------------------------ table ---

def table_frames(spec: dict, duration: float, size=(1920, 1080)):
    w, h = size
    cols = [str(c) for c in spec.get("columns", [])]
    rows = [[str(c) for c in r] for r in spec.get("rows", [])]
    title = str(spec.get("title", ""))
    portrait = h > w
    margin = int(w * (0.06 if portrait else 0.1))
    table_w = w - 2 * margin
    top = int(h * (0.22 if portrait else 0.2))
    avail_h = int(h * (0.6 if portrait else 0.68))
    row_h = min(int(avail_h / (len(rows) + 1)), int(h * (0.075 if portrait else 0.11)))
    first_w = table_w * (0.36 if len(cols) > 2 else 0.5)
    other_w = (table_w - first_w) / max(len(cols) - 1, 1)
    col_x = [margin] + [margin + first_w + k * other_w for k in range(len(cols) - 1)]
    col_w = [first_w] + [other_w] * (len(cols) - 1)
    cell_size = int(row_h * 0.36)
    title_font = _fit(title, "Black", int(h * (0.045 if portrait else 0.065)), table_w)
    head_font = font("Bold", int(cell_size * 0.85))

    def cell_font(text, width):
        return _fit(text, "SemiBold", cell_size, int(width - row_h * 0.5))

    base = background(w, h)
    n = int(duration * FPS)
    for f in range(n):
        t = f / FPS
        img = base.copy().convert("RGBA")
        fade = _fade(t, duration)
        # title slides down
        k = ease_out(t / 0.5)
        _alpha_text(img, (margin, int(top - row_h * 1.25 - (1 - k) * 40)), title, title_font, TEXT, k * fade)
        bar_w = int(table_w * 0.12 * ease_out((t - 0.2) / 0.5))
        if bar_w > 0:
            ImageDraw.Draw(img).rectangle([margin, top - int(row_h * 0.25), margin + bar_w,
                                           top - int(row_h * 0.25) + 6], fill=ACCENT + (int(255 * fade),))
        # header
        hk = ease_out((t - 0.3) / 0.4)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for c, name in enumerate(cols):
            x = col_x[c] + row_h * 0.25
            hl = c == len(cols) - 1 and len(cols) > 2
            d.text((x, top + row_h / 2), name.upper(),
                   font=_fit(name.upper(), "Bold", head_font.size, int(col_w[c] - row_h * 0.4)),
                   fill=(ACCENT_2 if hl else MUTED) + (int(255 * hk * fade),), anchor="lm")
        img.alpha_composite(layer)
        # rows slide in from the right, one after another
        for r, row in enumerate(rows):
            rk = ease_out((t - 0.6 - r * 0.28) / 0.45)
            if rk <= 0:
                continue
            y = top + (r + 1) * row_h
            dx = int((1 - rk) * w * 0.25)
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            a = int(255 * rk * fade)
            d.rounded_rectangle([margin + dx, y + 4, margin + table_w + dx, y + row_h - 4],
                                radius=int(row_h * 0.18), fill=(ROW_A if r % 2 == 0 else ROW_B) + (int(230 * rk * fade),))
            for c, val in enumerate(row):
                hl = c == len(cols) - 1 and len(cols) > 2
                if hl:
                    d.rounded_rectangle([col_x[c] + dx + 6, y + 10, col_x[c] + col_w[c] + dx - 6, y + row_h - 10],
                                        radius=int(row_h * 0.15), fill=ACCENT + (int(70 * rk * fade),))
                weight_font = cell_font(val, col_w[c])
                d.text((col_x[c] + dx + row_h * 0.25, y + row_h / 2), val, font=weight_font,
                       fill=(TEXT if c else MUTED) + (a,), anchor="lm")
            img.alpha_composite(layer)
        yield img.convert("RGB")


# ------------------------------------------------------------------- stat ---

_NUM = re.compile(r"^(?P<pre>[^\d]*)(?P<num>\d[\d,]*(?:\.\d+)?)(?P<post>.*)$")


def _counted(value: str, k: float) -> str:
    m = _NUM.match(value.strip())
    if not m:
        return value
    raw = m.group("num").replace(",", "")
    target = float(raw)
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    cur = target * k
    text = f"{cur:,.{decimals}f}" if "," in m.group("num") else f"{cur:.{decimals}f}"
    return f"{m.group('pre')}{text}{m.group('post')}"


def stat_frames(spec: dict, duration: float, size=(1920, 1080)):
    w, h = size
    value, label = str(spec.get("value", "")), str(spec.get("label", ""))
    vfont = _fit(value, "Black", int(h * (0.13 if h > w else 0.22)), int(w * 0.86))
    lfont = _fit(label.upper(), "Bold", int(h * (0.028 if h > w else 0.042)), int(w * 0.84))
    base = background(w, h)
    cx, cy = w // 2, int(h * 0.46)
    for f in range(int(duration * FPS)):
        t = f / FPS
        img = base.copy().convert("RGBA")
        fade = _fade(t, duration)
        k = ease_out(t / 1.1)
        scale_in = ease_out(t / 0.4)
        # glow ring
        ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
        rad = int(min(w, h) * 0.32 * (0.85 + 0.15 * scale_in))
        ImageDraw.Draw(ring).ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=ACCENT + (int(90 * fade),), width=6)
        img.alpha_composite(ring.filter(ImageFilter.GaussianBlur(2)))
        _alpha_text(img, (cx, cy), _counted(value, k), vfont, TEXT, scale_in * fade, anchor="mm")
        lk = ease_out((t - 0.5) / 0.5)
        _alpha_text(img, (cx, int(cy + vfont.size * 0.75 + (1 - lk) * 20)), label.upper(), lfont, ACCENT_2, lk * fade, anchor="mm")
        line_w = int(w * 0.18 * ease_out((t - 0.3) / 0.6))
        if line_w > 0:
            ImageDraw.Draw(img).rectangle([cx - line_w, int(cy + vfont.size * 0.55), cx + line_w,
                                           int(cy + vfont.size * 0.55) + 6], fill=ACCENT + (int(255 * fade),))
        yield img.convert("RGB")


def stat_badge(spec: dict, t: float, duration: float, size=(1920, 1080)) -> Image.Image:
    """A number laid over the footage (not a full screen): slides in, counts
    up, slides out. Transparent RGBA frame for time t of the badge."""
    w, h = size
    portrait = h > w
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    value, label = str(spec.get("value", "")), str(spec.get("label", "")).upper()
    vfont = _fit(value, "Black", int(h * (0.065 if portrait else 0.11)), int(w * (0.8 if portrait else 0.42)))
    lfont = _fit(label, "Bold", int(h * (0.017 if portrait else 0.026)), int(w * (0.8 if portrait else 0.42)))
    pad = int(h * 0.025)
    bw = int(max(vfont.getlength(_counted(value, 1.0)), lfont.getlength(label)) + pad * 2.4)
    bh = int(vfont.size * 1.05 + lfont.size * 1.6 + pad * 1.6)
    k_in, k_out = ease_out(t / 0.35), ease_out((duration - t) / 0.3)
    k = min(k_in, k_out)
    x = int(w * 0.04 - (1 - k) * (bw + w * 0.04))
    y = int(h * (0.16 if portrait else 0.6))
    panel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=int(pad * 0.8), fill=(10, 14, 28, 215))
    d.rectangle([0, int(pad * 0.6), int(pad * 0.28), bh - int(pad * 0.6)], fill=ACCENT_2 + (255,))
    d.text((int(pad * 1.2), pad), _counted(value, ease_out(t / 0.9)), font=vfont, fill=TEXT, anchor="la")
    d.text((int(pad * 1.2), int(pad + vfont.size * 1.12)), label, font=lfont, fill=ACCENT_2, anchor="la")
    img.paste(panel, (x, y), panel)
    if k < 1:
        img.putalpha(img.getchannel("A").point(lambda a: int(a * max(k, 0))))
    return img


# ------------------------------------------------------------------ title ---

def card_frames(spec: dict, duration: float, size=(1920, 1080)):
    """A product name card: used when no real picture of the model exists,
    instead of showing some other device."""
    return title_frames(0, spec.get("title", ""), duration, size, kicker=spec.get("label") or "")


def title_frames(number: int, title: str, duration: float, size=(1920, 1080), kicker: str = None):
    w, h = size
    tfont = _fit(title, "Black", int(h * (0.06 if h > w else 0.1)), int(w * 0.84))
    kfont = font("Bold", int(h * (0.022 if h > w else 0.032)))
    kicker = f"PART {number:02d}" if kicker is None else kicker
    base = background(w, h)
    x = int(w * 0.08)
    y = int(h * 0.5)
    for f in range(int(duration * FPS)):
        t = f / FPS
        img = base.copy().convert("RGBA")
        fade = _fade(t, duration, 0.3)
        k = ease_out(t / 0.45)
        _alpha_text(img, (x, y - tfont.size * 0.9), kicker, kfont, ACCENT, k * fade, anchor="ls")
        tk = ease_out((t - 0.12) / 0.5)
        _alpha_text(img, (int(x + (1 - tk) * 60), y), title, tfont, TEXT, tk * fade, anchor="lm")
        bar = int(w * 0.84 * ease_in_out((t - 0.25) / 0.7))
        if bar > 0:
            ImageDraw.Draw(img).rectangle([x, int(y + tfont.size * 0.75), x + bar, int(y + tfont.size * 0.75) + 5],
                                          fill=ACCENT + (int(200 * fade),))
        yield img.convert("RGB")


# --------------------------------------------------------------- overlays ---

def overlay_png(path: str, size=(1920, 1080), status: str = None, source: str = None,
                label: str = None, credit: str = None, heading: str = None, accent: tuple = None) -> str:
    """Transparent PNG laid over a photo/video shot. `accent` is the video's theme colour."""
    accent = tuple(accent) if accent else None
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(min(w, h) * 0.035)
    portrait = h > w
    s = min(w, h) / 1080
    if status in STATUS_COLORS:
        bfont = font("Black", int(30 * s))
        sfont = font("SemiBold", int(26 * s))
        tag = status.upper()
        src = f"via {source}" if source else ""
        tw = bfont.getlength(tag)
        sw = sfont.getlength(src) if src else 0
        bh = int(56 * s)
        y0 = pad + (int(h * 0.08) if portrait else 0)
        d.rounded_rectangle([pad, y0, pad + tw + 36 * s, y0 + bh], radius=int(10 * s), fill=STATUS_COLORS[status] + (235,))
        d.text((pad + 18 * s, y0 + bh / 2), tag, font=bfont, fill=(255, 255, 255), anchor="lm")
        if src:
            x1 = pad + tw + 36 * s
            d.rounded_rectangle([x1 + 8 * s, y0, x1 + 8 * s + sw + 32 * s, y0 + bh], radius=int(10 * s), fill=(0, 0, 0, 170))
            d.text((x1 + 24 * s, y0 + bh / 2), src, font=sfont, fill=TEXT, anchor="lm")
    if label:
        lfont = font("Black", int(28 * s))
        lw = lfont.getlength(label)
        y0 = pad + (int(h * 0.08) if portrait else 0)
        d.rounded_rectangle([w - pad - lw - 36 * s, y0, w - pad, y0 + int(56 * s)], radius=int(10 * s), fill=(0, 0, 0, 180),
                            outline=(accent or ACCENT_2) + (255,), width=3)
        d.text((w - pad - 18 * s, y0 + 28 * s), label, font=lfont, fill=accent or ACCENT_2, anchor="rm")
    if heading and not portrait:
        hfont = _fit(heading, "Bold", int(34 * s), int(w * 0.5))
        hw = hfont.getlength(heading)
        y0 = h - pad - int(70 * s)
        d.rounded_rectangle([pad, y0, pad + hw + 44 * s, y0 + int(62 * s)], radius=int(8 * s), fill=(0, 0, 0, 170))
        d.rectangle([pad, y0, pad + 8 * s, y0 + int(62 * s)], fill=(accent or ACCENT) + (255,))
        d.text((pad + 26 * s, y0 + 31 * s), heading, font=hfont, fill=TEXT, anchor="lm")
    if credit:
        cfont = font("Regular", int(20 * s))
        text = credit[:90]
        d.text((w - pad, h - pad * (3.2 if portrait else 0.6)), text, font=cfont,
               fill=(255, 255, 255, 170), anchor="rs", stroke_width=2, stroke_fill=(0, 0, 0, 160))
    img.save(path)
    return path


def caption_png(path: str, text: str, size=(1080, 1920)) -> str:
    """Large Shorts caption, centred in the lower third."""
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    words = text.split()
    lines, cur = [], ""
    fnt = font("Black", int(w * 0.075))
    for word in words:
        trial = (cur + " " + word).strip()
        if fnt.getlength(trial) > w * 0.84 and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    y = int(h * 0.7)
    for i, line in enumerate(lines[:3]):
        d.text((w // 2, y + i * fnt.size * 1.15), line, font=fnt, fill=(255, 255, 255),
               anchor="mm", stroke_width=8, stroke_fill=(0, 0, 0))
    img.save(path)
    return path
