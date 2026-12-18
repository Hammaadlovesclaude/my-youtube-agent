"""Thumbnail, description, title, tags and upload metadata for a rendered explainer.

  python -m agent.explainer.package --work workdir/explainer/2026-12-19 --out workdir/explainer/2026-12-19/out

Reads <work>/edl_resolved.json and <out>/build.json (written by the renderer); writes thumbnail.jpg,
description.txt, title.txt, tags.txt and meta.json next to the video.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import schema, timing
from .render.design import ACCENT, BG, FONT_DIR, WHITE
from .render.tools import FFMPEG

W, H = 1280, 720
LEFT = 62
MAX_TEXT_W = 900


def _barlow(px: int):
    return ImageFont.truetype(str(FONT_DIR / "BarlowCondensed-Black.ttf"), px)


def background(work: str, edl: dict, out_jpg: str) -> Image.Image | None:
    """A frame from the first 3D clip, else the first photo."""
    assets = os.path.join(work, "assets")
    for b in schema.beats(edl):
        v = b["visual"]
        if v.get("type") == "blender" and os.path.exists(os.path.join(assets, f"{v['asset']}.mp4")):
            subprocess.run([FFMPEG, "-y", "-v", "error", "-ss", "3.2", "-i", os.path.join(assets, f"{v['asset']}.mp4"),
                            "-frames:v", "1", "-q:v", "2", out_jpg], check=True)
            return Image.open(out_jpg).convert("RGB")
    for b in schema.beats(edl):
        v = b["visual"]
        if v.get("type") == "photo" and os.path.exists(os.path.join(assets, f"{v['asset']}.jpg")):
            return Image.open(os.path.join(assets, f"{v['asset']}.jpg")).convert("RGB")
    return None


def thumbnail(bg: Image.Image | None, lines: list[str], number: str, out: str) -> str:
    base = ImageOps.fit(bg, (W, H), Image.LANCZOS) if bg else Image.new("RGB", (W, H), BG)
    base = Image.blend(base, Image.new("RGB", (W, H), BG), 0.08)
    # dark gradient on the left so the title always reads
    ramp = Image.linear_gradient("L").rotate(270).resize((W, H))     # white at the left, black at the right
    alpha = ramp.point(lambda v: int(min(1.0, max(0.0, (v / 255 - 0.12) / 0.88)) ** 1.2 * 195))
    base = Image.composite(Image.new("RGB", (W, H), BG), base, alpha)
    lines = [ln.upper() for ln in lines]
    size = 124
    while size > 60 and max(_barlow(size).getlength(ln) for ln in lines) > MAX_TEXT_W:
        size -= 4
    font, pitch = _barlow(size), int(size * 1.09)
    last_base = 500
    shadow = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shadow)
    d = ImageDraw.Draw(base)
    ys = [last_base - pitch * (len(lines) - 1 - i) for i in range(len(lines))]
    for ln, y in zip(lines, ys):
        sd.text((LEFT + 4, y + 5), ln, font=font, fill=190, anchor="ls")
    nfont = _barlow(52 if len(number) <= 18 else 42)
    sd.text((LEFT + 3, 612 + 4), number, font=nfont, fill=190, anchor="ls")
    shadow = shadow.filter(ImageFilter.GaussianBlur(9))
    base.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow)
    d = ImageDraw.Draw(base)
    for n, (ln, y) in enumerate(zip(lines, ys)):
        d.text((LEFT, y), ln, font=font, fill=ACCENT if n == len(lines) - 1 else WHITE, anchor="ls")
    d.rectangle([LEFT, 531, LEFT + 260, 535], fill=ACCENT)
    d.text((LEFT, 612), number, font=nfont, fill=WHITE, anchor="ls")
    base.save(out, quality=92)
    return out


def stamp(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def music_credit(name: str) -> str:
    try:
        from ..longform import render
        return render.music_credit([name]) or ""
    except Exception:  # noqa: BLE001 - the Air venv is minimal; the credit text is fixed anyway
        return (f'Music: "{name}" by Kevin MacLeod (incompetech.com), licensed under Creative Commons: '
                "By Attribution 4.0 (creativecommons.org/licenses/by/4.0/)")


def credit_lines(edl: dict) -> list[str]:
    seen, out = set(), []
    for b in schema.beats(edl):
        c = b["visual"].get("credit")
        if b["visual"].get("type") == "photo" and c and c["page"] not in seen:
            seen.add(c["page"])
            out.append(f'- "{c["title"]}" by {c["author"]}, {c["license"]}, {c["page"]}')
    return out


def description(edl: dict, build: dict, when: datetime) -> str:
    chapters = []
    for i, ch in enumerate(build["chapters"]):
        chapters.append(f"{stamp(ch['start']) if i else '0:00'} {'Intro' if i == 0 else ch['title']}")
    names = ", ".join(s["title"] for s in edl["sources"])
    tags = [t.replace(" ", "").replace("#", "") for t in edl["tags"][:4]]
    parts = [edl["description_hook"].strip(), "Chapters:\n" + "\n".join(chapters),
             f"Sources: Wikipedia articles on {names} ({when.strftime('%B %Y')}).",
             ("Photo credits (Wikimedia Commons and Openverse):\n" + "\n".join(credit_lines(edl))
              if credit_lines(edl) else ""),
             "3D animations and graphics made for this video.\n" + music_credit(build["music"].rsplit(".", 1)[0]),
             " ".join("#" + t for t in tags if t)]
    return "\n\n".join(p for p in parts if p)


def tags_text(edl: dict) -> str:
    tags, total = [], 0
    for t in edl["tags"]:
        t = str(t).strip().replace("<", "").replace(">", "")
        if t and t.lower() not in {x.lower() for x in tags} and total + len(t) < 450:
            tags.append(t[:100])
            total += len(t) + 1
    return ", ".join(tags)


def package(edl: dict, work: str, out: str, build: dict, when: datetime) -> dict:
    os.makedirs(out, exist_ok=True)
    bg = background(work, edl, os.path.join(out, "thumb_bg.jpg"))
    tt = edl["thumbnail_text"]
    thumbnail(bg, tt["lines"], tt["number"], os.path.join(out, "thumbnail.jpg"))
    for name in ("thumb_bg.jpg",):
        if os.path.exists(os.path.join(out, name)):
            os.remove(os.path.join(out, name))
    desc = description(edl, build, when)
    files = {"title.txt": edl["title"][:100], "description.txt": desc, "tags.txt": tags_text(edl)}
    for name, body in files.items():
        with open(os.path.join(out, name), "w") as f:
            f.write(body)
    flat = schema.beats(edl)
    meta = {"date": edl["date"], "topic": edl["topic"], "wiki_title": edl["wiki_title"], "title": edl["title"][:100],
            "duration_seconds": round(build["duration"], 1), "sources": edl["sources"],
            "voice": build.get("voice"), "timings": timing.load(work),
            "photos": sum(1 for b in flat if b["visual"].get("type") == "photo"),
            "blender_beats": sum(1 for b in flat if b["visual"].get("type") == "blender")}
    with open(os.path.join(out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    with open(os.path.join(args.work, "edl_resolved.json")) as f:
        edl = json.load(f)
    with open(os.path.join(args.out, "build.json")) as f:
        build = json.load(f)
    package(edl, args.work, args.out, build, datetime.strptime(edl["date"], "%Y-%m-%d"))
    print(f"[package] thumbnail, description, title, tags, meta written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
