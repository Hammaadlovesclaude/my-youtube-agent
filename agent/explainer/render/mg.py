"""Motion-graphic kinds. Each draws onto a Canvas (1920x1080 design space) at time t of a
beat that lasts `dur` seconds. Everything animates in over ~0.6 s and keeps drifting."""
import math
import random
import re
from difflib import SequenceMatcher

from .design import (A, ACCENT, BG, DIM, GREY, M, PANEL, RED, WHITE, clamp, ease_back, ease_in,
                    ease_io, ease_out, mix, prog)

KINDS = {}
R = 1770  # right content edge


def kind(name):
    def deco(fn):
        KINDS[name] = fn
        return fn
    return deco


# ------------------------------------------------------------------ helpers --
def furniture(C, t):
    """registration marks + slow ruler along the bottom edge: the same on every MG frame"""
    C.ox = C.oy = 0
    for (x, y, sx, sy) in ((64, 64, 1, 1), (1856, 64, -1, 1), (64, 1016, 1, -1), (1856, 1016, -1, -1)):
        C.hline(x, x + 22 * sx if sx > 0 else x - 22, y, GREY, 2, alpha=0.35)
        C.vline(x, y, y + 22 * sy if sy > 0 else y - 22, GREY, 2, alpha=0.35)
    off = (t * 9) % 48
    for i in range(-1, 41):
        x = 96 + i * 48 - off
        if 96 <= x <= 1824:
            major = (i % 5 == 0)
            C.vline(x, 1016 - (14 if major else 7), 1016, GREY, 2, alpha=0.20 if major else 0.12)


def drift(C, t, amp=7.0):
    C.ox = math.sin(t * 0.45) * amp
    C.oy = math.cos(t * 0.37) * amp * 0.55


def scanner(C, y, t, x0=M, x1=R, a=1.0, grow=1.0):
    xe = x0 + (x1 - x0) * grow
    C.hline(x0, xe, y, DIM, 2, alpha=a)
    seg = 200
    pos = x0 + ((t * 280) % (x1 - x0 + seg)) - seg
    xa, xb = max(x0, pos), min(xe, pos + seg)
    if xb > xa:
        C.hline(xa, xb, y, ACCENT, 2, alpha=a)


def tab_text(C, x, y, s, kind, size, color, alpha=1.0, anchor="l", weight=None):
    """tabular digits: every digit/comma gets a fixed cell so counters never jitter"""
    cell = C.measure("0", kind, size, weight)
    widths = [cell if (c.isdigit()) else C.measure(c, kind, size, weight) for c in s]
    total = sum(widths)
    cx = x - (total / 2 if anchor == "m" else total if anchor == "r" else 0)
    for c, w in zip(s, widths):
        off = (w - C.measure(c, kind, size, weight)) / 2 if c.isdigit() else 0
        C.text(cx + off, y, c, kind, size, color, alpha, "ls", weight)
        cx += w
    return total


def fmt_num(v, decimals=0):
    return f"{v:,.{decimals}f}"


def fmt_value(v, unit):
    """returns (number_text, unit_text)"""
    vs = f"{v:g}" if abs(v - round(v)) > 1e-9 else f"{int(round(v))}"
    if unit.startswith("$"):
        return "$" + vs + unit[1:], ""
    if unit.startswith("%"):
        return vs + "%", unit[1:].strip()
    parts = unit.split(" ", 1)
    if parts[0] in ("M", "B", "T", "K"):
        return vs + parts[0], parts[1] if len(parts) > 1 else ""
    return vs, unit


def cap_h(size):  # Barlow Condensed cap height
    return size * 0.70


def best_lines(C, text, kind, sizes, maxw, max_lines, weight=None, prefer=None):
    """largest size that wraps into <= max_lines (first trying `prefer` lines down to
    the 3rd-smallest size, so headlines favour two bigger lines over three)"""
    if prefer:
        for s in sizes[: max(1, len(sizes) - 2)]:
            if len(C.wrap(text, kind, s, maxw, weight)) <= prefer:
                return s, C.wrap_balanced(text, kind, s, maxw, weight)
    for s in sizes:
        if len(C.wrap(text, kind, s, maxw, weight)) <= max_lines:
            return s, C.wrap_balanced(text, kind, s, maxw, weight)
    s = sizes[-1]
    return s, C.wrap_balanced(text, kind, s, maxw, weight)


# ---------------------------------------------------------------- big_number --
@kind("big_number")
def big_number(C, p, t, dur):
    val, label = str(p.get("value", "")), p.get("label", "")
    col = RED if p.get("negative") else ACCENT
    size = C.fit_size(val, "num", 470, R - M)
    cap = cap_h(size)
    drop = size * 0.2 + 16
    block = cap + drop + 90
    base = 540 - block / 2 + cap
    for i, ch in enumerate(val):
        a = A(t, 0.05 + 0.04 * i, 0.55)
        x = M + C.measure(val[:i], "num", size)
        C.text(x, base, ch, "num", size, col, alpha=a, rise=(1 - a) * size * 0.55)
    g = A(t, 0.55, 0.7)
    scanner(C, base + drop, t, M, R, 1.0, grow=g)
    C.text(M, base + drop + 80, label, "text", 56, WHITE, alpha=A(t, 0.75, 0.5), weight=500,
           rise=(1 - A(t, 0.75, 0.5)) * 30, maxw=R - M)


# --------------------------------------------------------------- strike_list --
@kind("strike_list")
def strike_list(C, p, t, dur):
    items = p.get("items", [])
    n = max(1, len(items))
    size = 230
    step = 330
    first = 540 - (n - 1) * step / 2 + cap_h(size) / 2
    nsz = 120
    wn = C.measure("NOT", "num", nsz) + 44
    for i, it in enumerate(items):
        base = first + i * step
        a = A(t, 0.1 + 0.3 * i, 0.55)
        sk = ease_io(prog(t, 0.9 + 0.8 * i, 0.4))
        col = mix(WHITE, GREY, 1 - 0.55 * sk) if sk > 0 else WHITE
        C.text(M, base, "NOT", "num", nsz, RED, alpha=a, rise=(1 - a) * 60)
        w, _ = C.text(M + wn, base, it, "num", size, col, alpha=a, rise=(1 - a) * 90)
        if sk > 0:
            yy = base - cap_h(size) * 0.36
            C.rect(M + wn - 24, yy - 7, M + wn - 24 + (w + 48) * sk, yy + 7, fill=RED)


# ---------------------------------------------------------------- title_card --
@kind("title_card")
def title_card(C, p, t, dur):
    text = str(p.get("text", p.get("title", ""))).upper()
    size, lines = best_lines(C, text, "num", [280, 250, 220, 190, 165, 140], R - M, 3, prefer=2)
    lh = size * 0.98
    block = len(lines) * lh
    top = 540 - block / 2 + 10
    g = A(t, 0.0, 0.8)
    C.hline(M, M + 190 * g, top - 62, ACCENT, 2)
    for i, ln in enumerate(lines):
        a = A(t, 0.15 + 0.14 * i, 0.6)
        C.text(M, top + (i + 1) * lh - size * 0.08, ln, "num", size, WHITE, alpha=a, rise=(1 - a) * size * 0.6)
    scanner(C, top + block + 64, t, M, R, 1.0, grow=A(t, 0.5, 0.9))


# ---------------------------------------------------------------- name_cards --
@kind("name_cards")
def name_cards(C, p, t, dur):
    items, sub = p.get("items", []), p.get("sub", "")
    n = max(1, len(items))
    gap = 40
    w = min(560, (R - M - gap * (n - 1)) / n)
    h = 400
    total_w = n * w + (n - 1) * gap
    block_h = h + (130 if sub else 0)
    top = (1080 - block_h) / 2
    for i, name in enumerate(items):
        a = A(t, 0.1 + 0.2 * i, 0.6)
        x0 = M + i * (w + gap)
        y0 = top + (1 - a) * 60
        C.rect(x0, y0, x0 + w, y0 + h, fill=PANEL, outline=DIM, width=2, alpha=a)
        C.hline(x0, x0 + w * ease_out(prog(t, 0.3 + 0.2 * i, 0.6)), y0 + 1, ACCENT, 2)
        ini = "".join(wd[0] for wd in name.split()[:2]).upper()
        C.text(x0 + 40, y0 + 40 + cap_h(190) + 20, ini, "num", 190, ACCENT, alpha=a)
        C.text(x0 + 40, y0 + h - 44, name, "text", 50, WHITE, alpha=a, weight=700, maxw=w - 80)
    if sub:
        a = A(t, 0.2 + 0.2 * n, 0.6)
        yb = top + h + 90
        C.hline(M, M + 60, yb - 16, ACCENT, 2, alpha=a)
        C.text(M + 84, yb, sub, "text", 52, GREY, alpha=a, weight=500, maxw=R - M - 84)


# --------------------------------------------------------------------- quote --
@kind("quote")
def quote(C, p, t, dur):
    text, by = "\u201c" + str(p.get("text", "")) + "\u201d", p.get("by", "")
    size, lines = best_lines(C, text, "text", [104, 94, 84, 76, 68], 1380, 4, weight=650)
    lh = size * 1.18
    block = len(lines) * lh + (110 if by else 0)
    top = 540 - block / 2
    grow = ease_out(prog(t, 0.0, 0.7))
    C.rect(M, top, M + 8, top + block * grow, fill=ACCENT)
    x0 = M + 64
    wi = 0
    for li, ln in enumerate(lines):
        x = x0
        base = top + (li + 1) * lh - size * 0.18
        for word in ln.split(" "):
            a = A(t, 0.2 + 0.075 * wi, 0.4)
            w, _ = C.text(x, base, word, "text", size, WHITE, alpha=a, weight=650, rise=(1 - a) * 26)
            x += w + C.measure(" ", "text", size, 650)
            wi += 1
    if by:
        a = A(t, min(0.2 + 0.075 * wi + 0.2, 2.2), 0.6)
        C.text(x0, top + len(lines) * lh + 62, "\u2014  " + by, "text", 48, GREY, alpha=a, weight=600)


# ---------------------------------------------------------------- date_stamp --
@kind("date_stamp")
def date_stamp(C, p, t, dur):
    date, sub = str(p.get("date", "")).upper(), p.get("sub", "")
    size = C.fit_size(date, "num", 340, R - M)
    cap = cap_h(size)
    base = 540 - 40 + cap / 2
    a = A(t, 0.05, 0.4)
    sc = 1 + 0.16 * (1 - ease_out(prog(t, 0.05, 0.45)))
    s2 = size * sc
    m = re.search(r"(\d{4})$", date)
    head, year = (date[:m.start()], m.group(1)) if m else (date, "")
    w1, _ = C.text(M, base, head, "num", s2, WHITE, alpha=a)
    if year:
        C.text(M + w1, base, year, "num", s2, ACCENT, alpha=a)
    top = base - cap - 56
    C.hline(M, M + (R - M) * A(t, 0.1, 0.8), top, WHITE, 2, alpha=0.9)
    # ruler with a sweeping marker
    ry = base + 56
    g = A(t, 0.2, 0.7)
    for i in range(0, int((R - M) / 30) + 1):
        x = M + i * 30
        if x > M + (R - M) * g:
            break
        C.vline(x, ry, ry + (34 if i % 5 == 0 else 18), GREY, 2, alpha=0.8 if i % 5 == 0 else 0.5)
    mx = M + (R - M) * (0.12 + 0.7 * ease_io(prog(t, 0.4, 1.8)) + 0.02 * math.sin(t * 0.8))
    C.rect(mx - 3, ry - 14, mx + 3, ry + 48, fill=ACCENT, alpha=g)
    if sub:
        sa = A(t, 0.8, 0.6)
        C.text(M, ry + 130, sub, "text", 60, WHITE, alpha=sa, weight=500, rise=(1 - sa) * 24, maxw=R - M)


# ----------------------------------------------------------------- word_morph --
@kind("word_morph")
def word_morph(C, p, t, dur):
    a_w, b_w, sub = str(p.get("from", "")), str(p.get("to", "")), p.get("sub", "")
    size = min(C.fit_size(a_w, "num", 360, R - M), C.fit_size(b_w, "num", 360, R - M))
    base = 540 + cap_h(size) / 2 - 30
    sm = SequenceMatcher(None, a_w.lower(), b_w.lower(), autojunk=False)
    pair, used_a, used_b = {}, set(), set()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                pair[i1 + k] = j1 + k
                used_a.add(i1 + k)
                used_b.add(j1 + k)
    xa = [M + C.measure(a_w[:i], "num", size) for i in range(len(a_w))]
    xb = [M + C.measure(b_w[:j], "num", size) for j in range(len(b_w))]
    mt = ease_io(prog(t, 1.5, 1.0))
    old = mix(WHITE, BG, 0.75)
    for i, ch in enumerate(a_w):
        ap = A(t, 0.1 + 0.07 * i, 0.5)
        if i in pair:
            x = xa[i] + (xb[pair[i]] - xa[i]) * mt
            C.text(x, base, ch, "num", size, old, alpha=ap * (1 - mt), rise=(1 - ap) * size * 0.5)
            C.text(x, base, b_w[pair[i]], "num", size, ACCENT, alpha=ap * mt)
        else:
            C.text(xa[i], base - mt * 70, ch, "num", size, old, alpha=ap * (1 - mt), rise=(1 - ap) * size * 0.5)
    for j, ch in enumerate(b_w):
        if j not in used_b:
            C.text(xb[j], base + (1 - mt) * 70, ch, "num", size, ACCENT, alpha=mt)
    if sub:
        sa = A(t, 2.3, 0.6)
        scanner(C, base + 56, t, M, R, 1.0, grow=A(t, 0.3, 1.0))
        C.text(M, base + 140, sub, "text", 58, GREY, alpha=sa, weight=500, rise=(1 - sa) * 24)


# ------------------------------------------------------------------- headline --
@kind("headline")
def headline(C, p, t, dur):
    text = str(p.get("text", "")).upper()
    size, lines = best_lines(C, text, "num", [260, 230, 200, 175, 150], R - M, 3, prefer=2)
    lh = size * 0.98
    block = len(lines) * lh
    top = 540 - block / 2
    after = False
    for i, ln in enumerate(lines):
        a = A(t, 0.1 + 0.2 * i, 0.55)
        x = M
        for word in ln.split(" "):
            col = ACCENT if after else WHITE
            w, _ = C.text(x, top + (i + 1) * lh - size * 0.08, word, "num", size, col, alpha=a,
                          rise=(1 - a) * size * 0.6)
            x += w + C.measure(" ", "num", size)
            if word.endswith(":"):
                after = True
    C.hline(M, M + 160 * A(t, 0.0, 0.7), top - 56, WHITE, 2)
    scanner(C, top + block + 60, t, M, R, 1.0, grow=A(t, 0.4, 0.9))


# ---------------------------------------------------------------- people_grid --
@kind("people_grid")
def people_grid(C, p, t, dur):
    n_from, n_to = int(p.get("from", 100)), int(p.get("to", 40))
    cols = 10
    rows = math.ceil(n_from / cols)
    dx, dy, fh = 86, 84, 66
    x0, y0 = M + 20, 1080 / 2 - (rows - 1) * dy / 2 - fh / 2
    order = list(range(n_from))
    random.Random(5).shuffle(order)
    rank = {idx: k for k, idx in enumerate(order)}
    cut = max(1.7, min(3.0, dur * 0.35))
    removed = 0
    for i in range(n_from):
        r_, c_ = divmod(i, cols)
        cx, top = x0 + c_ * dx, y0 + r_ * dy
        a = A(t, 0.05 + 0.007 * i, 0.4)
        col, alpha, off = WHITE, a, 0
        if rank[i] < n_from - n_to:
            ts = cut + rank[i] * 0.035
            f = prog(t, ts, 0.5)
            if f > 0:
                col = mix(RED, WHITE, ease_out(clamp(f * 3)))
                alpha = a * (1 - ease_in(clamp((f - 0.3) / 0.7)))
                off = 18 * ease_in(clamp((f - 0.3) / 0.7))
            if t >= ts + 0.5:
                removed += 1
        C.figure(cx, top + off - (1 - a) * 14, fh, col, alpha)
    count = n_from - removed
    bx = 1130
    C.text(bx, 240, "PEOPLE", "text", 40, GREY, alpha=A(t, 0.3), weight=700, tracking=8)
    tab_text(C, bx, 640, str(count), "num", 520, WHITE if count > n_to else ACCENT, alpha=A(t, 0.2, 0.6))
    d = n_from - count
    if d > 0:
        C.text(bx, 860, f"\u2212{d}", "num", 150, RED, alpha=clamp(d / 6))
    C.hline(bx, R, 700, DIM, 2)
    C.hline(bx, bx + (R - bx) * (count / n_from), 700, ACCENT if count <= n_to else WHITE, 2)


# -------------------------------------------------------------------- counter --
@kind("counter")
def counter(C, p, t, dur):
    to, label = float(p.get("to", 0)), p.get("label", "")
    run = clamp(dur * 0.55, 2.0, 3.4)
    f = ease_out(prog(t, 0.3, run))
    s = fmt_num(round(to * f))
    full = fmt_num(round(to))
    size = C.fit_size(full, "num", 480, R - M)
    cap = cap_h(size)
    drop = size * 0.2 + 16
    base = 540 - (cap + drop + 90) / 2 + cap
    tab_text(C, M, base, s, "num", size, ACCENT, alpha=A(t, 0.0, 0.3))
    C.hline(M, R, base + drop, DIM, 2)
    C.hline(M, M + (R - M) * f, base + drop, ACCENT, 2)
    C.text(M, base + drop + 80, label, "text", 58, WHITE, alpha=A(t, 0.5, 0.5), weight=500, maxw=R - M)


# ------------------------------------------------------------- dot_survivors --
@kind("dot_survivors")
def dot_survivors(C, p, t, dur):
    total = int(p.get("total", 70))
    names = p.get("survivors", [])
    cols = 14
    rows = math.ceil(total / cols)
    cs, rs = (R - M - 40) / (cols - 1), 128
    y0 = 360
    rnd = random.Random(11)
    jit = [(rnd.uniform(-20, 20), rnd.uniform(-18, 18)) for _ in range(total)]
    mid = rows // 2
    surv = []
    for j in range(len(names)):
        col = int(round((j + 1) * (cols - 1) / (len(names) + 1)))
        surv.append(min(total - 1, mid * cols + col))
    order = list(range(total))
    random.Random(3).shuffle(order)
    cut = max(1.8, min(3.2, dur * 0.35))
    alive = total
    for i in range(total):
        r_, c_ = divmod(i, cols)
        x, y = M + 20 + c_ * cs + jit[i][0], y0 + r_ * rs + jit[i][1]
        a = A(t, 0.05 + 0.012 * i, 0.4)
        if i in surv:
            k = surv.index(i)
            g = ease_out(prog(t, cut + 1.4, 0.6))
            C.circle(x, y, 18 + 14 * g, mix(ACCENT, WHITE, g) if g > 0 else WHITE, alpha=a)
            if g > 0:
                C.line(x, y - 40, x, y - 112, ACCENT, 3, alpha=g)
                C.text(x, y - 140, names[k], "text", 60, WHITE, alpha=g, weight=700, anchor="ms",
                       rise=(1 - g) * 20)
        else:
            ts = cut + order.index(i) * 0.03
            f = prog(t, ts, 0.5)
            col = mix(RED, WHITE, ease_out(clamp(f * 3))) if f > 0 else WHITE
            C.circle(x, y + 16 * ease_in(f), 18 * (1 - 0.5 * f), col, alpha=a * (1 - ease_in(f)))
            if t >= ts + 0.5:
                alive -= 1
    n_alive = max(alive, len(surv))
    wn = tab_text(C, M, 230, str(n_alive), "num", 200, ACCENT if n_alive <= len(surv) else WHITE, alpha=A(t, 0.2))
    C.text(M + wn + 28, 230, "startups", "text", 58, GREY, alpha=A(t, 0.4), weight=500)


# ------------------------------------------------------------------ cpu_vs_gpu --
def chip(C, x, y, s, a):
    for i in range(12):
        o = 44 + i * ((s - 88) / 11)
        for (x0, y0, x1, y1) in ((x + o - 6, y - 30, x + o + 6, y - 6), (x + o - 6, y + s + 6, x + o + 6, y + s + 30),
                                 (x - 30, y + o - 6, x - 6, y + o + 6), (x + s + 6, y + o - 6, x + s + 30, y + o + 6)):
            C.rect(x0, y0, x1, y1, fill=DIM, alpha=a)
    C.rect(x, y, x + s, y + s, fill=PANEL, outline=GREY, width=2, alpha=a)


@kind("cpu_vs_gpu")
def cpu_vs_gpu(C, p, t, dur):
    s = 600
    ya = 300
    xl, xr = M + 30, R - s - 30
    for (x, title, sub, d) in ((xl, "CPU", p.get("left", "8 big cores, one task at a time"), 0.1),
                               (xr, "GPU", p.get("right", "hundreds of tiny cores, all at once"), 0.3)):
        a = A(t, d, 0.6)
        chip(C, x, ya, s, a)
        C.text(x, ya - 70, title, "num", 130, WHITE, alpha=a)
        C.text(x, ya + s + 96, sub, "text", 40, GREY, alpha=a, weight=500, maxw=s + 100)
    # CPU: 8 cores, one active at a time
    pad = 46
    cw, chh, g = (s - 2 * pad - 24) / 2, (s - 2 * pad - 3 * 22) / 4, 22
    period = 0.55
    k = (t - 0.7) / period
    act = int(k) % 8 if k >= 0 else -1
    frac = (k % 1) if k >= 0 else 0
    cyc = int(k) // 8 if k >= 0 else 0
    for i in range(8):
        c_, r_ = i % 2, i // 2
        x = xl + pad + c_ * (cw + 24)
        y = ya + pad + r_ * (chh + g)
        C.rect(x, y, x + cw, y + chh, outline=DIM if k < 0 else GREY, width=2, alpha=A(t, 0.3 + 0.05 * i))
        if k >= 0 and i < act:
            C.rect(x + 2, y + 2, x + cw - 2, y + chh - 2, fill=mix(ACCENT, BG, 0.28))
        if k >= 0 and i == act:
            C.rect(x + 2, y + 2, x + 2 + (cw - 4) * ease_out(frac), y + chh - 2, fill=ACCENT)
    # GPU: 400 tiny cores, all lit together
    n = 20
    cell = (s - 2 * 40) / n
    cyc2 = 1.5
    ph = ((t - 0.9) % cyc2) / cyc2 if t >= 0.9 else -1
    for i in range(n):
        for j in range(n):
            x = xr + 40 + i * cell
            y = ya + 40 + j * cell
            base_a = A(t, 0.4 + 0.004 * (i + j), 0.4)
            C.rect(x + 2, y + 2, x + cell - 2, y + cell - 2, fill=DIM, alpha=base_a)
            if ph >= 0:
                lit = ease_out(clamp(ph / 0.12)) * (1 - 0.75 * clamp((ph - 0.7) / 0.3))
                tw = 0.82 + 0.18 * math.sin(i * 1.3 + j * 0.9 + t * 3)
                C.rect(x + 2, y + 2, x + cell - 2, y + cell - 2, fill=ACCENT, alpha=lit * tw)


# ------------------------------------------------------------------ pixel_fill --
@kind("pixel_fill")
def pixel_fill(C, p, t, dur):
    cols, rows, cs = 32, 18, 24
    w, h = cols * cs, rows * cs
    xl, xr = M, R - w
    y0 = 330
    total = cols * rows

    def color(i, j):
        v = 0.5 + 0.28 * math.sin(i * 0.31 + j * 0.17) + 0.22 * math.sin(j * 0.77 - i * 0.43 + 1.3)
        if (i * 7 + j * 13) % 29 == 0 and v > 0.55:
            return ACCENT
        return mix(WHITE, mix(GREY, BG, 0.45), clamp(v))

    fill_t = clamp(dur * 0.85, 3.2, 12.0)
    n_left = int(clamp((t - 0.7) / fill_t) * total)
    right_a = A(t, 1.0, 0.3)
    for (x, title, d) in ((xl, "ONE AT A TIME", 0.1), (xr, "ALL AT ONCE", 0.25)):
        a = A(t, d, 0.6)
        C.text(x, y0 - 40, title, "text", 44, WHITE, alpha=a, weight=800, tracking=6)
        C.rect(x - 2, y0 - 2, x + w + 2, y0 + h + 2, outline=GREY, width=2, alpha=a)
    for j in range(rows):
        for i in range(cols):
            idx = j * cols + i
            c = color(i, j)
            x0 = xl + i * cs
            yy = y0 + j * cs
            if idx < n_left:
                C.rect(x0, yy, x0 + cs, yy + cs, fill=c)
            else:
                C.rect(x0, yy, x0 + cs, yy + cs, fill=PANEL, alpha=A(t, 0.2))
            C.rect(xr + i * cs, yy, xr + (i + 1) * cs, yy + cs, fill=PANEL, alpha=A(t, 0.2) * (1 - right_a))
            if right_a > 0:
                C.rect(xr + i * cs, yy, xr + (i + 1) * cs, yy + cs, fill=c, alpha=right_a)
    if 0 <= n_left < total:
        ci, cj = n_left % cols, n_left // cols
        C.rect(xl + ci * cs - 2, y0 + cj * cs - 2, xl + ci * cs + cs + 2, y0 + cj * cs + cs + 2, outline=WHITE, width=2)
    yb = y0 + h + 100
    tab_text(C, xl, yb, f"{n_left}", "num", 100, ACCENT if n_left < total else WHITE, alpha=A(t, 0.4))
    C.text(xl + C.measure("0000", "num", 100) + 24, yb, f"of {total} pixels", "text", 40, GREY, alpha=A(t, 0.4), weight=500)
    tab_text(C, xr, yb, f"{total if right_a > 0.99 else int(total * right_a)}", "num", 100, ACCENT, alpha=A(t, 0.4))
    C.text(xr + C.measure("0000", "num", 100) + 24, yb, f"of {total} pixels", "text", 40, GREY, alpha=A(t, 0.4), weight=500)


# ----------------------------------------------------------------------- swap --
@kind("swap")
def swap(C, p, t, dur):
    out, inn, label = str(p.get("out", "")), str(p.get("in", "")), p.get("label", "")
    rh, g, n = 96, 18, 6
    top = 300
    slot = 2
    C.text(M, 215, label, "text", 60, WHITE, alpha=A(t, 0.0, 0.5), weight=700, maxw=R - M)
    C.hline(M, M + (R - M) * A(t, 0.1, 0.8), 250, DIM, 2)
    rnd = random.Random(2)
    widths = [rnd.uniform(0.22, 0.5) for _ in range(n)]
    for i in range(n):
        y = top + i * (rh + g)
        a = A(t, 0.15 + 0.07 * i, 0.5)
        C.rect(M, y, R, y + rh, outline=DIM, width=2, alpha=a)
        if i != slot:
            C.rect(M + 36, y + rh / 2 - 10, M + 36 + widths[i] * 600, y + rh / 2 + 10, fill=DIM, alpha=a)
            C.rect(R - 36 - 90, y + rh / 2 - 10, R - 36, y + rh / 2 + 10, fill=DIM, alpha=a)
    y = top + slot * (rh + g)
    t_strike, t_out, t_in = 1.2, 2.0, 2.35
    a0 = A(t, 0.4, 0.5)
    so = ease_in(prog(t, t_out, 0.55))
    sk = ease_io(prog(t, t_strike, 0.4))
    if so < 1:
        ox = -so * 500
        C.rect(M + ox, y, R + ox, y + rh, fill=mix(RED, BG, 0.16 * sk + 0.0), outline=RED if sk > 0 else DIM, width=2,
               alpha=a0 * (1 - so))
        C.text(M + 40 + ox, y + rh - 18, out, "num", 86, WHITE if sk < 0.5 else mix(WHITE, GREY, 0.5), alpha=a0 * (1 - so))
        wout = C.measure(out, "num", 86)
        if sk > 0:
            C.rect(M + 30 + ox, y + rh / 2 - 4, M + 30 + ox + (wout + 20) * sk, y + rh / 2 + 4, fill=RED, alpha=1 - so)
        C.text(R - 40 + ox, y + rh / 2 + 14, "OUT", "text", 40, RED, alpha=a0 * (1 - so) * sk, weight=800, tracking=6, anchor="rs")
    si = ease_out(prog(t, t_in, 0.6))
    if si > 0:
        ox = (1 - si) * 700
        C.rect(M + ox, y, R + ox, y + rh, fill=mix(ACCENT, BG, 0.14), outline=ACCENT, width=2, alpha=si)
        C.text(M + 40 + ox, y + rh - 18, inn, "num", 86, ACCENT, alpha=si)
        C.text(R - 40 + ox, y + rh / 2 + 14, "IN", "text", 40, ACCENT, alpha=si, weight=800, tracking=6, anchor="rs")


# ----------------------------------------------------------------- code_typing --
KEYWORDS = {"__global__", "void", "int", "float", "double", "if", "for", "return", "const"}


def tokenize(line):
    out = []
    i = line.find("//")
    code, com = (line, "") if i < 0 else (line[:i], line[i:])
    for part in re.findall(r"\s+|\w+|[^\w\s]", code):
        out.append((part, ACCENT if part in KEYWORDS else WHITE))
    if com:
        out.append((com, GREY))
    return out


@kind("code_typing")
def code_typing(C, p, t, dur):
    lines = [str(x) for x in p.get("lines", [])]
    longest = max((len(x) for x in lines), default=1)
    size = 50
    while size > 30 and C.measure("M" * longest, "mono", size) > (R - M) - 200:
        size -= 2
    cw = C.measure("M", "mono", size)
    lh = size * 1.55
    n = len(lines)
    ph = n * lh + 150
    top = (1080 - ph) / 2
    a = A(t, 0.0, 0.5)
    C.rect(M, top, R, top + ph, fill=PANEL, outline=DIM, width=2, alpha=a)
    C.hline(M, R, top + 72, DIM, 2, alpha=a)
    C.text(M + 36, top + 50, p.get("file", "add.cu"), "text", 36, GREY, alpha=a, weight=600)
    C.rect(R - 52, top + 28, R - 36, top + 44, fill=ACCENT, alpha=a * (0.5 + 0.5 * (t % 1.2 < 0.6)))
    total = sum(len(x) for x in lines)
    speed = total / clamp(dur * 0.7, 2.0, 7.0)
    typed = int(max(0.0, t - 0.5) * speed)
    budget = typed
    cur = None
    for li, ln in enumerate(lines):
        y = top + 72 + 40 + (li + 1) * lh - lh * 0.28
        C.text(M + 36, y, str(li + 1), "mono", size * 0.8, DIM, alpha=a)
        nchars = min(len(ln), max(0, budget))
        taken = 0
        for seg, col in tokenize(ln):
            if taken >= nchars:
                break
            part = seg[: nchars - taken]
            x_seg = M + 140 + taken * cw
            C.text(x_seg, y, part, "mono", size, col)
            taken += len(part)
        if budget >= 0 and budget <= len(ln) and cur is None:
            cur = (M + 140 + nchars * cw, y)
        budget -= len(ln)
    if cur is None and lines:
        cur = (M + 140 + len(lines[-1]) * cw, top + 72 + 40 + n * lh - lh * 0.28)
    if cur and (t < 0.5 or (t * 1.7) % 1 < 0.6):
        C.rect(cur[0], cur[1] - size * 0.82, cur[0] + cw * 0.9, cur[1] + size * 0.22, fill=ACCENT, alpha=a)


# -------------------------------------------------------------------- flywheel --
@kind("flywheel")
def flywheel(C, p, t, dur):
    items = [str(x) for x in p.get("items", [])]
    n = max(1, len(items))
    cx, cy, rx, ry = 960, 540, 600, 300
    bw, bh = 430, 104

    def pt(u):  # u in turns, 0 = top, clockwise
        a = u * 2 * math.pi
        return cx + rx * math.sin(a), cy - ry * math.cos(a)

    ga = A(t, 0.0, 0.6)
    # marching dashes
    steps = 360
    dash, gap = 7, 5
    off = int(t * 14)
    for s in range(0, steps, dash + gap):
        s0 = (s + off) % steps
        pts = [pt(((s0 + q) % steps) / steps) for q in range(dash + 1)]
        C.polyline(pts, GREY, 4, alpha=0.55 * ga)
    # arrowheads mid-way between nodes
    for i in range(n):
        u = (i + 0.5) / n
        x, y = pt(u)
        x2, y2 = pt(u + 0.004)
        ang = math.atan2(y2 - y, x2 - x)
        L = 28
        tip = (x + math.cos(ang) * L, y + math.sin(ang) * L)
        l1 = (x + math.cos(ang + 2.5) * L, y + math.sin(ang + 2.5) * L)
        l2 = (x + math.cos(ang - 2.5) * L, y + math.sin(ang - 2.5) * L)
        C.polygon([tip, l1, l2], ACCENT, alpha=A(t, 0.4 + 0.2 * i, 0.4))
    # token
    period = 1.7 * n
    tu = ((t - 0.8) / period) % 1.0 if t > 0.8 else None
    C.ring(cx, cy, 120, 7, ACCENT, alpha=0.55 * ga, frac=0.72, start=t * 38)
    C.ring(cx, cy, 120, 7, DIM, alpha=ga, frac=0.28, start=t * 38 + 260)
    for i in range(n):
        x, y = pt(i / n)
        a = A(t, 0.15 + 0.2 * i, 0.5)
        hl = 0.0
        if tu is not None:
            d = abs(((tu - i / n) + 0.5) % 1.0 - 0.5) * n  # distance in node slots
            hl = clamp(1 - d / 0.45)
        C.rect(x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2, fill=mix(ACCENT, BG, hl) if hl > 0 else BG,
               outline=ACCENT if hl > 0.1 else GREY, width=2, alpha=a)
        C.text(x, y + 16, items[i], "text", 46, mix(BG, WHITE, hl) if hl > 0.5 else WHITE, alpha=a, weight=700,
               anchor="ms", maxw=bw - 36)
    if tu is not None:
        x, y = pt(tu)
        C.circle(x, y, 13, WHITE)


# ------------------------------------------------------------------------ bars --
@kind("bars")
def bars(C, p, t, dur):
    data = p.get("data", [])
    unit = p.get("unit", "")
    lower = bool(p.get("lower_is_better"))
    n = max(1, len(data))
    vals = [float(v) for _, v in data]
    best = (min(vals) if lower else max(vals)) if vals else 0
    vmax = max(vals) if vals else 1
    gap = 56
    bh = min(130, (700 - gap * (n - 1)) / n)
    top = 540 - (n * bh + (n - 1) * gap) / 2 - 10
    x0, maxlen = M + 350, 800
    C.vline(x0 - 14, top - 20, top + n * bh + (n - 1) * gap + 20, GREY, 2, alpha=A(t, 0.0))
    for i, (lab, v) in enumerate(data):
        v = float(v)
        y = top + i * (bh + gap)
        a = A(t, 0.1 + 0.15 * i, 0.5)
        f = ease_out(prog(t, 0.45 + 0.28 * i, 1.1))
        is_best = abs(v - best) < 1e-9
        col = ACCENT if is_best else mix(WHITE, BG, 0.5)
        C.text(x0 - 44, y + bh / 2 + cap_h(86) / 2, str(lab), "num", 86, WHITE, alpha=a, anchor="rs", maxw=300)
        C.rect(x0, y, x0 + max(2, maxlen * (v / vmax) * f), y + bh, fill=col, alpha=a)
        cur = v * f
        dec = 1 if (v != int(v)) else 0
        shown = f"{cur:.{dec}f}"
        num, un = fmt_value(float(shown), unit)
        if dec:
            num = shown + ("%" if unit.startswith("%") else "") if not unit.startswith("$") else "$" + shown + unit[1:]
        bx = x0 + max(2, maxlen * (v / vmax) * f) + 30
        w = tab_text(C, bx, y + bh / 2 + cap_h(100) / 2, num, "num", 100, col if is_best else WHITE, alpha=a)
        if un:
            C.text(bx + w + 16, y + bh / 2 + cap_h(100) / 2, un, "text", 40, GREY, alpha=a, weight=500)
    if lower:
        C.text(R, top + n * bh + (n - 1) * gap + 90, "lower is better", "text", 38, GREY, alpha=A(t, 1.0), weight=500, anchor="rs")


# ------------------------------------------------------------------ milestones --
@kind("milestones")
def milestones(C, p, t, dur):
    pts = p.get("points", [])
    unit = p.get("unit", "")
    n = max(2, len(pts))
    x0, x1, yb, yt = 330, R - 40, 850, 210
    vmax = max(float(v) for _, v in pts)
    top_v = math.ceil(vmax)
    step = 1 if top_v <= 6 else math.ceil(top_v / 5)
    ga = A(t, 0.0, 0.5)
    for v in range(0, top_v + 1, step):
        y = yb - (yb - yt) * v / top_v
        C.hline(x0 - 40, x1 + 20, y, DIM, 2, alpha=ga)
        num, un = fmt_value(v, unit)
        C.text(x0 - 64, y + 13, num + un, "text", 38, GREY, alpha=ga, anchor="rs", weight=500)
    xs = [x0 + 40 + i * (x1 - x0 - 40) / (n - 1) for i in range(n)]
    ys = [yb - (yb - yt) * float(v) / top_v for _, v in pts]
    segs = [math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(n - 1)]
    total = sum(segs)
    draw_t = clamp(dur * 0.7, 2.5, 6.5)
    f = ease_io(prog(t, 0.5, draw_t)) * total
    line, acc = [(xs[0], ys[0])], 0.0
    for i, sg in enumerate(segs):
        if f >= acc + sg:
            line.append((xs[i + 1], ys[i + 1]))
        else:
            r_ = max(0.0, (f - acc) / sg)
            line.append((xs[i] + (xs[i + 1] - xs[i]) * r_, ys[i] + (ys[i + 1] - ys[i]) * r_))
            break
        acc += sg
    C.polyline(line, ACCENT, 8)
    reach = 0.0
    for i, (lab, v) in enumerate(pts):
        if i:
            reach += segs[i - 1]
        lo, hi = 0.0, draw_t
        for _ in range(24):
            mid = (lo + hi) / 2
            if ease_io(mid / draw_t) * total >= reach - 1e-6:
                hi = mid
            else:
                lo = mid
        a = A(t, 0.5 + hi, 0.4)
        if a <= 0:
            continue
        pop = ease_back(a)
        last = i == len(pts) - 1
        C.rect(xs[i] - 1, ys[i], xs[i] + 1, yb, fill=DIM, alpha=a)
        C.circle(xs[i], ys[i], (17 if last else 14) * pop, ACCENT if last else WHITE)
        C.circle(xs[i], ys[i], 6 * pop, BG)
        num, un = fmt_value(float(v), unit)
        C.text(xs[i], ys[i] - 38, num + un, "num", 104 if last else 84, ACCENT if last else WHITE,
               alpha=a, anchor="ms", rise=(1 - a) * 20)
        C.text(xs[i], yb + 64, str(lab), "text", 38, WHITE if last else GREY, alpha=a, anchor="ms", weight=600)


# ----------------------------------------------------------------------- donut --
@kind("donut")
def donut(C, p, t, dur):
    v, label = float(p.get("value", 0)), p.get("label", "")
    cx, cy, Rr, wd = 520, 540, 310, 78
    f = ease_out(prog(t, 0.3, 1.8))
    C.ring(cx, cy, Rr, wd, DIM, alpha=A(t, 0, 0.4))
    if f > 0.002:
        C.ring(cx, cy, Rr, wd, ACCENT, frac=v / 100 * f)
    C.ring(cx, cy, Rr + 40, 2, DIM, alpha=A(t, 0.2, 0.6))
    ang = t * 0.5
    C.circle(cx + (Rr + 39) * math.sin(ang), cy - (Rr + 39) * math.cos(ang), 8, ACCENT, alpha=A(t, 0.6))
    shown = f"{round(v * f)}%"
    size = 230
    w = C.measure(shown, "num", size)
    tab_text(C, cx, cy + cap_h(size) / 2, shown, "num", size, WHITE, alpha=A(t, 0.2), anchor="m")
    lx = 1000
    size2, lines = best_lines(C, label, "text", [84, 76, 68, 60], R - lx, 4, weight=700)
    block = len(lines) * size2 * 1.2
    top = 540 - block / 2
    C.hline(lx, lx + 120 * A(t, 0.2, 0.7), top - 40, ACCENT, 2)
    for i, ln in enumerate(lines):
        a = A(t, 0.5 + 0.12 * i, 0.5)
        C.text(lx, top + (i + 1) * size2 * 1.2 - 14, ln, "text", size2, WHITE, alpha=a, weight=700, rise=(1 - a) * 26)


# ----------------------------------------------------------------------- recap --
@kind("recap")
def recap(C, p, t, dur):
    items = [str(x) for x in p.get("items", [])]
    n = max(1, len(items))
    rh = min(150, 760 / n)
    top = 540 - n * rh / 2
    step = clamp(dur * 0.6 / n, 0.7, 3.2)
    cur = -1
    for i, it in enumerate(items):
        ts = 0.5 + i * step
        a = A(t, ts, 0.55)
        if a > 0:
            cur = i
    for i, it in enumerate(items):
        ts = 0.5 + i * step
        a = A(t, ts, 0.55)
        y = top + i * rh
        C.hline(M, M + (R - M) * A(t, ts, 0.7), y, DIM, 2)
        if a <= 0:
            continue
        parts = re.split(r"\s{2,}", it, maxsplit=1)
        year, txt = (parts[0], parts[1]) if len(parts) == 2 else ("", it)
        fresh = i == cur
        base = y + rh / 2 + cap_h(110) / 2
        C.text(M, base, year, "num", 110, ACCENT if fresh else mix(ACCENT, BG, 0.55), alpha=a, rise=(1 - a) * 40)
        C.text(M + 360, y + rh / 2 + 25, txt, "text", 66, WHITE if fresh else mix(WHITE, BG, 0.62), alpha=a, weight=600,
               rise=(1 - a) * 40, maxw=R - M - 360)
    C.hline(M, M + (R - M) * A(t, 0.5 + (n - 1) * step, 0.7), top + n * rh, DIM, 2)


# -------------------------------------------------------------------- end_card --
@kind("end_card")
def end_card(C, p, t, dur):
    lines = p.get("lines", ["SUBSCRIBE", "FOR MORE"])
    size = 260
    top = 150
    for i, ln in enumerate(lines):
        a = A(t, 0.1 + 0.2 * i, 0.6)
        C.text(M, top + (i + 1) * size * 0.95, ln, "num", size, ACCENT if i == len(lines) - 1 else WHITE, alpha=a,
               rise=(1 - a) * size * 0.6)
    bx0, by0, bx1, by1 = M, 790, M + 640, 920
    click = clamp(dur * 0.4, 2.0, 3.2)
    ba = A(t, 0.6, 0.5)
    done = t >= click + 0.12
    sc = 1 - 0.04 * math.sin(prog(t, click, 0.3) * math.pi)
    cx_, cy_ = (bx0 + bx1) / 2, (by0 + by1) / 2
    hw, hh = (bx1 - bx0) / 2 * sc, (by1 - by0) / 2 * sc
    if not done:
        C.rect(cx_ - hw, cy_ - hh, cx_ + hw, cy_ + hh, fill=ACCENT, alpha=ba)
        C.text(cx_, cy_ + cap_h(92) / 2, "SUBSCRIBE", "num", 92, BG, alpha=ba, anchor="ms")
    else:
        c = A(t, click + 0.12, 0.3)
        C.rect(cx_ - hw, cy_ - hh, cx_ + hw, cy_ + hh, outline=GREY, width=2)
        wtxt = C.measure("SUBSCRIBED", "num", 92)
        x_t = cx_ + 36
        C.text(x_t, cy_ + cap_h(92) / 2, "SUBSCRIBED", "num", 92, GREY, anchor="ms", alpha=c)
        xc = x_t - wtxt / 2 - 64
        C.polyline([(xc, cy_ + 2), (xc + 18, cy_ + 22), (xc + 52, cy_ - 22)], ACCENT, 9, alpha=c)
    g = ease_io(prog(t, 1.0, max(0.5, click - 1.0)))
    sx, sy = 1500, 1000
    tx, ty = cx_ + 290, cy_ + 34
    mx, my = sx + (tx - sx) * g, sy + (ty - sy) * g
    C.polygon([(mx, my), (mx, my + 74), (mx + 20, my + 56), (mx + 36, my + 90), (mx + 50, my + 83), (mx + 34, my + 50),
               (mx + 58, my + 50)], WHITE, alpha=A(t, 0.8, 0.4))


def render_mg(C, p, t, dur):
    furniture(C, t)
    drift(C, t)
    fn = KINDS.get(p.get("kind"))
    if fn is None:
        fn = KINDS["title_card"]
        p = {"text": f"[{p.get('kind')}]"}
    fn(C, p, t, dur)
    C.ox = C.oy = 0
