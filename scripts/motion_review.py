"""
Review renders for the motion graphics (no network, no upload):

  python scripts/motion_review.py sheets [theme ...]   one contact sheet PNG per theme
  python scripts/motion_review.py video                a ~45 s 1920x1080 sample with transitions
  python scripts/motion_review.py short                a ~20 s 1080x1920 sample
  python scripts/motion_review.py transitions          a sheet of every transition at mid-point

Output goes to $MOTION_REVIEW_DIR (default /private/tmp/claude-501/motion-review).
"""
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from agent.longform import render  # noqa: E402
from agent.longform.motion import catalog, renderer, samples, themes, transitions  # noqa: E402

OUT = os.getenv("MOTION_REVIEW_DIR", "/private/tmp/claude-501/motion-review")
os.makedirs(OUT, exist_ok=True)


def placeholder_photos(workdir: str, n: int = 6, size=(1600, 1000)) -> list[str]:
    """Stand-ins for press photos: a studio-lit slab on a gradient, in different tints."""
    paths = []
    tints = [(60, 90, 160), (150, 70, 60), (40, 120, 100), (120, 100, 40), (90, 60, 130), (50, 50, 60)]
    for i in range(n):
        w, h = size
        img = Image.new("RGB", size)
        d = ImageDraw.Draw(img)
        t = tints[i % len(tints)]
        for y in range(h):
            k = y / h
            d.line([(0, y), (w, y)], fill=tuple(int(c * (1.1 - .7 * k)) for c in t))
        cx, cy = w * (.35 + .3 * (i % 3) / 2), h * .52
        pw, ph = w * .2, h * .72
        d.rounded_rectangle([cx - pw / 2 + 18, cy - ph / 2 + 24, cx + pw / 2 + 18, cy + ph / 2 + 24], radius=48, fill=(0, 0, 0))
        body = Image.new("RGB", size)
        bd = ImageDraw.Draw(body)
        bd.rounded_rectangle([cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2], radius=48, fill=(24, 26, 30), outline=(140, 146, 156), width=5)
        bd.rounded_rectangle([cx - pw / 2 + 14, cy - ph / 2 + 14, cx + pw / 2 - 14, cy + ph / 2 - 14], radius=36, fill=tuple(int(c * .55) for c in t))
        bd.ellipse([cx - 18, cy - ph / 2 + 30, cx + 18, cy - ph / 2 + 66], fill=(10, 10, 12))
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2], radius=48, fill=255)
        img.paste(body, (0, 0), mask)
        img = img.filter(ImageFilter.GaussianBlur(1.2))
        p = os.path.join(workdir, f"photo{i}.jpg")
        img.save(p, quality=92)
        paths.append(p)
    return paths


def media_shot(path, d, variant):
    return {"kind": "media", "visual": {"product": "Demo Phone 1"}, "asset": {"type": "image", "path": path, "credit": ""},
            "duration": d, "variant": variant}


def sample_shots(photos, kinds, total, seed, per_graphic=3.4, per_photo=2.2):
    rnd = random.Random(seed)
    shots, t, i, k = [], 0.0, 0, 0
    pat = ["m", "g", "m", "g", "g", "m", "g", "m", "g", "g"]
    while t < total - .5:
        if pat[i % len(pat)] == "m":
            d = per_photo + rnd.random() * .6
            shots.append(media_shot(photos[len(shots) % len(photos)], d, len(shots)))
        else:
            kind = kinds[k % len(kinds)]
            k += 1
            d = max(per_graphic, catalog.min_seconds(kind))
            shots.append({"kind": kind, "visual": samples.sample_for_kind(kind), "duration": d})
        t += shots[-1]["duration"]
        i += 1
    return shots


def render_sample(name, size, total, look, seed, workdir):
    os.makedirs(workdir, exist_ok=True)
    photos = placeholder_photos(workdir)
    kinds = [k for k in catalog.KINDS if k not in ("callouts",)]
    random.Random(seed).shuffle(kinds)
    shots = sample_shots(photos, kinds, total, seed)
    dur = sum(s["duration"] for s in shots)
    ch = {"title": "Sample", "duration": dur, "claims": [], "visuals": []}
    out = os.path.join(OUT, name)
    job = {"chapter": ch, "shots": shots, "size": size, "index": 0, "start": 0.0, "seed": seed, "overlays": [],
           "out": out}
    render._decorate([shots], [ch], [job], look, seed)
    render.render_chapter(job)
    print(f"{name}: {dur:.1f} s, look={look}")
    for s in shots:
        print("   ", s["kind"], s.get("gtype", ""), s.get("gvariant", ""), (s.get("transition") or {}).get("style", ""))
    return out


SHEET_TYPES = ["table_ruled", "versus_bars", "stat_giant", "quote_big", "gauge_dial", "timeline_rail", "price_tag", "proscons_split"]


def sheets(names):
    """One PNG per theme: 8 different graphic types, rotating through the layout variants."""
    r = renderer.get_renderer()
    for ti, theme in enumerate(names or themes.THEME_ORDER):
        look = {"theme": theme, "accent": 0, "personality": themes.PERSONALITIES[ti % 6]}
        tiles = []
        for i, typ in enumerate(SHEET_TYPES):
            kind, nv, _ = catalog.TYPES[typ]
            v = (ti + i) % nv
            spec = renderer.build_spec(typ, v, samples.sample_for_kind(kind), (1920, 1080), look, 6)
            tile = r.still(spec).resize((960, 540))
            ImageDraw.Draw(tile).text((8, 520), f"{theme} / {typ} / v{v}", fill=(255, 0, 255))
            tiles.append(tile)
        sheet = Image.new("RGB", (960 * 2, 540 * 4))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, ((i % 2) * 960, (i // 2) * 540))
        sheet.save(os.path.join(OUT, f"sheet_{theme}.png"))
        print("wrote", f"sheet_{theme}.png")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sheets"
    if cmd == "sheets":
        sheets(sys.argv[2:])
    elif cmd == "video":
        render_sample("sample_1080p.mp4", (1920, 1080), 45, {"theme": "spec", "accent": 0, "personality": "snappy"}, 7, "/private/tmp/claude-501/s/141790632899/scratchpad/sample_work")
    elif cmd == "short":
        render_sample("sample_short_1080x1920.mp4", (1080, 1920), 20, {"theme": "neon", "accent": 0, "personality": "kinetic"}, 11, "/private/tmp/claude-501/s/141790632899/scratchpad/sample_work_s")
