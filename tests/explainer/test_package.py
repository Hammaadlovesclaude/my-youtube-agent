import json
from datetime import datetime

import pytest
from PIL import Image

from agent.explainer import package, schema

BUILD = {"duration": 440.2, "music": "Ouroboros.mp3", "voice": "qwen", "lufs": -14.0,
         "chapters": [{"title": "Cold open", "start": 0.0}, {"title": "A Booth at Denny's", "start": 28.4},
                      {"title": "The Wrong Shape", "start": 78.0}, {"title": "The Answer", "start": 391.9}]}


def credited(edl):
    for i, b in enumerate([b for b in schema.beats(edl) if b["visual"]["type"] == "photo"]):
        b["visual"].update(asset=f"photo_{i:02d}", url=f"https://u/{i}",
                           credit={"title": f"Photo {i}.jpg", "author": "Hyins", "license": "CC BY 4.0",
                                   "page": f"https://commons.wikimedia.org/wiki/File:Photo_{i}.jpg"})
    return edl


def test_description_has_hook_chapters_sources_credits_and_music(edl):
    d = package.description(credited(edl), BUILD, datetime(2026, 12, 19))
    assert d.startswith("How did a company that made graphics cards")
    assert "0:00 Intro\n0:28 A Booth at Denny's\n1:18 The Wrong Shape\n6:32 The Answer" in d
    assert "Sources: Wikipedia articles on Nvidia, AlexNet, CUDA, GeForce 256 (December 2026)." in d
    assert '- "Photo 0.jpg" by Hyins, CC BY 4.0, https://commons.wikimedia.org/wiki/File:Photo_0.jpg' in d
    assert 'Music: "Ouroboros" by Kevin MacLeod' in d and "Creative Commons: By Attribution 4.0" in d
    assert d.rstrip().endswith("#nvidia #ai #gpu #jensenhuang")


def test_description_skips_the_credit_block_when_no_photo_survived(edl):
    for b in schema.beats(edl):
        if b["visual"]["type"] == "photo":
            b["visual"] = {"type": "mg", "kind": "headline", "text": "x"}
    assert "Photo credits" not in package.description(edl, BUILD, datetime(2026, 12, 19))


def test_tags_are_unique_and_short(edl):
    edl["tags"] = ["Nvidia", "nvidia", "ai chips"] + ["x" * 100] * 6
    t = package.tags_text(edl)
    assert t.startswith("Nvidia, ai chips") and len(t) < 500 and "nvidia, " not in t[5:]


def test_stamp():
    assert package.stamp(0) == "0:00" and package.stamp(391.9) == "6:32" and package.stamp(3725) == "62:05"


@pytest.mark.parametrize("bg", [None, "frame"])
def test_thumbnail_is_1280x720_and_the_title_sits_on_the_left(tmp_path, bg):
    img = None
    if bg:
        img = Image.new("RGB", (1920, 1080), (200, 200, 200))        # a bright frame: the gradient must still make text readable
    out = package.thumbnail(img, ["HOW A GAMING", "CHIP WON", "THE AI WORLD"], "$5,000,000,000,000", str(tmp_path / "t.jpg"))
    im = Image.open(out)
    assert im.size == (1280, 720)
    px = im.convert("RGB")
    if bg:
        assert sum(px.getpixel((x, 360))[0] for x in range(0, 40)) / 40 < 120     # dark enough behind the title
    # chartreuse accent present (last title line + rule)
    accent = [p for p in px.crop((60, 380, 700, 540)).getdata() if p[1] > 200 and p[2] < 90 and p[0] > 150]
    assert len(accent) > 800


def test_long_titles_shrink_to_fit(tmp_path):
    out = package.thumbnail(None, ["THE CHIP THAT NEARLY", "BANKRUPTED", "THE ENTIRE INDUSTRY"], "1971", str(tmp_path / "t.jpg"))
    im = Image.open(out).convert("RGB")
    right = [im.getpixel((x, 300)) for x in range(980, 1280, 10)]
    assert max(sum(p) for p in right) < 200       # nothing bright spilled into the right third


def test_package_writes_every_file(edl, tmp_path):
    from agent.explainer import timing
    work, out = tmp_path / "work", tmp_path / "out"
    (work / "assets").mkdir(parents=True)
    Image.new("RGB", (1600, 900), (30, 60, 20)).save(work / "assets" / "photo_00.jpg")
    credited(edl)
    meta = package.package(edl, str(work), str(out), BUILD, datetime(2026, 12, 19))
    for name in ("thumbnail.jpg", "description.txt", "title.txt", "tags.txt", "meta.json"):
        assert (out / name).exists()
    assert json.loads((out / "meta.json").read_text())["voice"] == "qwen"
    assert meta["photos"] == 8 and meta["blender_beats"] == 8 and timing.load(str(work)) == {}
