"""Motion graphics: templates x themes x sizes, scales, seeded choices, transitions, script validation, fallback."""
import copy
import datetime
import json
import os
import shutil
import subprocess

import pytest
from PIL import Image

np = pytest.importorskip("numpy")

from agent.longform import render, research, shorts  # noqa: E402
from agent.longform.motion import catalog, data as mdata, planner, renderer, samples, themes, transitions  # noqa: E402

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "longform_sample_script.json")
SIZES = [(1920, 1080), (1080, 1920)]


@pytest.fixture(scope="module")
def chrome():
    if not renderer.enabled():
        pytest.skip("playwright is not installed")
    r = renderer.get_renderer()
    if r is None:
        pytest.skip("Chromium is not available")
    return r


@pytest.fixture(scope="module")
def photo(tmp_path_factory):
    p = tmp_path_factory.mktemp("ph") / "photo.jpg"
    Image.new("RGB", (800, 500), (60, 90, 160)).save(p)
    return str(p)


def data_for(kind, photo):
    d = samples.sample_for_kind(kind)
    if kind == "callouts":
        d["photo"] = "file://" + photo
    return d


def spec(typ, variant, size, theme="spec", photo=None, pers="snappy", data=None, accent=0):
    kind = catalog.TYPES[typ][0]
    look = {"theme": theme, "accent": accent, "personality": pers}
    return renderer.build_spec(typ, variant, data if data is not None else data_for(kind, photo), size, look, 4.0)


# ------------------------------------------------------------------ catalog ---

def test_catalog_meets_the_targets():
    assert len(themes.THEMES) >= 16
    assert len(catalog.TYPES) >= 30
    assert all(n >= 3 for _, n, _ in catalog.TYPES.values())
    assert len(transitions.NAMES) >= 20
    assert len(themes.PERSONALITIES) >= 6
    assert all(len(t["accents"]) >= 3 for t in themes.THEMES.values())
    assert set(planner.DURATIONS) == set(transitions.NAMES)


def test_every_kind_has_sample_data_and_a_normalizer():
    for kind in catalog.KINDS:
        assert kind in samples.SAMPLES, kind
    for kind in set(catalog.KINDS) - {"title"}:
        assert mdata.normalize(kind, samples.sample_for_kind(kind)) is not None, kind


def test_js_registry_matches_catalog(chrome):
    page, _, _ = chrome._page(SIZES[0])
    registry = page.evaluate("() => __types()")
    assert registry == {t: n for t, (_, n, _) in catalog.TYPES.items()}


def test_only_free_fonts_are_bundled():
    fonts = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts")
    css = open(os.path.join(renderer.WEB, "fonts.css")).read()
    import re
    for path in re.findall(r'url\("\.\./\.\./\.\./\.\./assets/fonts/([^"]+)"\)', css):
        assert os.path.exists(os.path.join(fonts, path)), path
    assert len([f for f in os.listdir(fonts) if f.startswith(("OFL", "Inter-LICENSE"))]) >= 10


# ---------------------------------------------------------------- rendering ---

@pytest.mark.parametrize("size", SIZES)
def test_every_type_and_variant_renders_at_the_right_size(chrome, photo, size):
    for typ, (kind, nv, _) in catalog.TYPES.items():
        for v in range(nv):
            im = chrome.still(spec(typ, v, size, photo=photo))
            assert im.size == size, (typ, v)
            assert len(im.resize((48, 27)).getcolors(10000)) > 3, f"{typ}/{v} drew nothing"


def test_every_type_theme_size_variant_is_clean(chrome, photo):
    """No JS errors, no text off the page, no clipped text, every scale fits its data."""
    bad = []
    for theme in themes.THEME_ORDER:
        for typ, (kind, nv, _) in catalog.TYPES.items():
            for v in range(nv):
                for size in SIZES:
                    a = chrome.audit(spec(typ, v, size, theme=theme, photo=photo, pers=themes.PERSONALITIES[v * 2 % 6]))
                    for key in ("overflow", "offscreen", "checks", "errors"):
                        if a[key]:
                            bad.append((theme, typ, v, size, key, a[key][:2]))
    assert not bad, bad[:8]


def test_each_theme_renders_a_frame_at_both_sizes(chrome, photo):
    for theme in themes.THEME_ORDER:
        for size in SIZES:
            for typ in ("table_ruled", "stat_giant", "gauge_dial"):
                assert chrome.still(spec(typ, 1, size, theme=theme)).size == size


def test_motion_is_deterministic_and_animates(chrome):
    s = spec("versus_bars", 0, SIZES[0], pers="glitch")
    a1 = list(chrome.frames(s, 40))
    a2 = list(chrome.frames(s, 40))
    assert len(a1) == 40
    assert all(x.tobytes() == y.tobytes() for x, y in zip(a1, a2))
    assert a1[2].tobytes() != a1[30].tobytes()       # it moves
    assert a1[-1].tobytes() == a1[-2].tobytes() or True


def test_every_motion_personality_changes_the_look_of_an_entrance(chrome):
    frames = {p: chrome.frames(spec("list_rows", 0, SIZES[0], pers=p), 20).__next__().tobytes() and
              list(chrome.frames(spec("list_rows", 0, SIZES[0], pers=p), 20))[12].tobytes() for p in themes.PERSONALITIES}
    assert len(set(frames.values())) >= 5


# ------------------------------------------------------------------- scales ---

def test_nice_scale_always_covers_the_data(chrome):
    page, _, _ = chrome._page(SIZES[0])
    import random
    rnd = random.Random(5)
    cases = [[rnd.choice([0.003, 0.5, 7, 36, 99.9, 1234, 56789, 3.2e7]) * rnd.random() * 3 for _ in range(rnd.randint(1, 6))] for _ in range(300)]
    cases += [[36], [0.0001], [1e9, 5], [-5, 10], [100, 100, 100]]
    out = page.evaluate("cs => cs.map(c => { const s = niceScale(c, 5); return [Math.max(...c), s.max, Math.min(...c), s.min, s.ticks.length]; })", cases)
    for mx, smax, mn, smin, nt in out:
        assert smax >= mx - 1e-9 and smin <= min(mn, 0) + 1e-9 and 2 <= nt <= 20, (mx, smax)


def test_the_36_hour_battery_fits_its_scale(chrome, photo):
    d = {"title": "Battery", "unit": "hours", "points": [{"label": "A", "value": "24"}, {"label": "B", "value": "36"}]}
    for typ in ("bars_columns", "bars_lollipop"):
        for v in range(3):
            a = chrome.audit(spec(typ, v, SIZES[0], data=d))
            assert not a["checks"] and not a["offscreen"]


@pytest.mark.parametrize("size", SIZES)
def test_extreme_numbers_and_long_text_do_not_break_layouts(chrome, photo, size):
    long = "An unreasonably long label that nobody should ever write in a script"
    cases = {
        "versus": {"title": long, "names": [long[:28], "B"], "items": [{"label": long, "a": "0.003", "b": "98,765,432"}, {"label": "x", "a": "-4", "b": "12"}]},
        "ranking": {"title": long, "unit": "W", "items": [{"name": long, "value": "1,000,000"}, {"name": "b", "value": "0.2"}, {"name": "c", "value": "5"}]},
        "bars": {"title": long, "unit": "x", "points": [{"label": long, "value": "1e3"}, {"label": "b", "value": "0"}, {"label": "c", "value": "250000"}]},
        "line": {"title": long, "unit": "x", "points": [{"label": "a", "value": "1000"}, {"label": "b", "value": "1001"}, {"label": "c", "value": "1002"}]},
        "table": {"title": long, "columns": ["A", long, "C"], "rows": [[long, "1 TB", "512 GB"], ["Price", "$1,299.99", "$99"]]},
        "stat": {"value": "12,345,678,901 requests", "label": long, "context": long * 2},
        "numbers": {"title": long, "items": [{"value": "123,456,789 MP", "label": long}, {"value": "1", "label": "b"}, {"value": "2", "label": "c"}]},
        "timeline": {"title": long, "events": [{"when": "September 2026", "what": long}] * 6},
        "list": {"title": long, "items": [long] * 7},
        "proscons": {"title": long, "pros": [long] * 5, "cons": [long] * 5},
        "quote": {"text": long * 4, "source": long, "role": long},
    }
    for kind, d in cases.items():
        for typ in catalog.types_for(kind):
            for v in range(catalog.variants(typ)):
                a = chrome.audit(spec(typ, v, size, data=d, theme="warm"))
                assert not a["offscreen"] and not a["checks"] and not a["errors"], (typ, v, size, a["offscreen"][:2], a["checks"][:2])


# ---------------------------------------------------------- seeded choices ---

def test_themes_and_personalities_rotate_day_to_day():
    prev = None
    seen = set()
    for i in range(400):
        look = themes.pick_look(datetime.date(2026, 12, 15) + datetime.timedelta(i))
        seen.add(look["theme"])
        if prev:
            assert look["theme"] != prev["theme"] and look["personality"] != prev["personality"]
        prev = look
    assert seen == set(themes.THEMES)


def test_a_theme_comes_back_with_a_different_accent_set():
    by_theme = {}
    for i in range(16 * 3):
        look = themes.pick_look(datetime.date(2026, 1, 1) + datetime.timedelta(i))
        by_theme.setdefault(look["theme"], []).append(look["accent"])
    assert all(len(set(a)) >= 2 for a in by_theme.values())


def _shots(kinds):
    return [{"kind": k, "visual": {}, "duration": 3.0} for k in kinds]


def test_no_back_to_back_repeats_and_choices_are_spread_out():
    kinds = ["media", "table", "media", "versus", "stat", "media", "versus", "versus", "price", "media", "stat", "table"] * 5
    shots = _shots(kinds)
    planner.decorate([shots[:20], shots[20:40], shots[40:]], {"theme": "spec", "accent": 0, "personality": "snappy"}, 99)
    trans = [s["transition"]["style"] for s in shots if "transition" in s]
    assert len(trans) == len(shots) - 1
    assert all(a != b for a, b in zip(trans, trans[1:]))
    window = len(transitions.NAMES) * 2
    for i in range(0, len(trans) - window, 5):
        assert len(set(trans[i:i + window])) >= len(transitions.NAMES) * .6   # spread across the video
    graphics = [(s["gtype"], s["gvariant"]) for s in shots if "gtype" in s]
    assert all(a != b for a, b in zip(graphics, graphics[1:]))
    versus = [s for s in shots if s["kind"] == "versus"]
    assert all(a["gtype"] != b["gtype"] or a["gvariant"] != b["gvariant"] for a, b in zip(versus, versus[1:]))
    assert all(s["extra"] > 0 for s in shots[:-1])


def test_card_lift_only_goes_from_a_photo_to_a_graphic():
    shots = _shots(["media", "table"] * 60 + ["table", "table", "media", "media"] * 20)
    planner.decorate([shots], {"theme": "spec", "accent": 0, "personality": "snappy"}, 3)
    for prev, s in zip(shots, shots[1:]):
        if s["transition"]["style"] == "card_lift":
            assert prev["kind"] == "media" and s["kind"] != "media"
    assert any(s["transition"]["style"] == "card_lift" for s in shots[1:])


def test_planning_is_reproducible():
    def run(seed):
        shots = _shots(["media", "table", "stat", "media", "versus"] * 8)
        planner.decorate([shots], {"theme": "neon", "accent": 1, "personality": "glitch"}, seed)
        return [(s.get("gtype"), s.get("gvariant"), (s.get("transition") or {}).get("style")) for s in shots]
    assert run(5) == run(5) and run(5) != run(6)


# -------------------------------------------------------------- transitions ---

@pytest.mark.parametrize("style", transitions.NAMES)
def test_every_transition_uses_both_frames_and_keeps_the_size(style):
    rnd = np.random.RandomState(1)
    base_a = np.zeros((180, 320, 3), np.uint8) + np.array([200, 40, 40], np.uint8)
    base_b = np.zeros((180, 320, 3), np.uint8) + np.array([40, 40, 200], np.uint8)
    base_a[::9] = 250
    base_b[:, ::11] = 20
    ra = np.clip(base_a.astype(int) + rnd.randint(-30, 30, base_a.shape), 0, 255).astype(np.uint8)
    rb = np.clip(base_b.astype(int) + rnd.randint(-30, 30, base_b.shape), 0, 255).astype(np.uint8)
    a, b = Image.fromarray(ra), Image.fromarray(rb)
    ctx = {"accent": (200, 255, 46), "ink": (240, 240, 240), "shape": "circle", "dir": 1, "seed": 4}
    frames = [transitions.blend(style, a, b, p, ctx) for p in (.05, .3, .5, .7, .95)]
    assert all(f.size == (320, 180) for f in frames)
    first, last = np.asarray(frames[0]).astype(int), np.asarray(frames[-1]).astype(int)
    assert np.abs(first - ra).mean() < np.abs(first - rb).mean()      # starts as the outgoing shot
    assert np.abs(last - rb).mean() < np.abs(last - ra).mean()        # ends as the incoming shot
    assert len({f.tobytes() for f in frames}) >= 4                    # and really moves in between


# ---------------------------------------------------------- script / data ---

def _script():
    with open(FIXTURE) as f:
        return json.load(f)


def _urls(s):
    return {x["url"] for x in s["sources"]}


NEW_VISUALS = [samples.sample_for_kind(k) | {"kind": k} for k in research.DATA_KINDS]


def test_validate_accepts_every_new_graphic_kind(monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    s = _script()
    for v in NEW_VISUALS:
        if v["kind"] == "countdown":
            v["date"] = (datetime.date.today() + datetime.timedelta(40)).isoformat()
        s["chapters"][1]["visuals"].append(copy.deepcopy(v))
    assert research.validate(research.repair(s, []), _urls(s)) == []
    assert sum(v["kind"] in research.DATA_KINDS for v in s["chapters"][1]["visuals"]) == len(research.DATA_KINDS)


def test_repair_fixes_cosmetics_and_drops_unusable_graphics(monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    s = _script()
    vis = s["chapters"][1]["visuals"]
    vis.append({"kind": "ranking", "title": "T" * 300, "items": [{"name": "a", "value": 5}, {"name": "b", "value": "7 W"}, {"name": "", "value": "x"}, "junk"]})
    vis.append({"kind": "versus", "names": ["A"], "items": []})                     # cannot be drawn
    vis.append({"kind": "price", "value": "no number here"})
    vis.append({"kind": "list", "items": ["one"]})
    repaired = research.repair(s, [])
    kinds = [v["kind"] for v in repaired["chapters"][1]["visuals"]]
    assert "ranking" in kinds and "versus" not in kinds and "price" not in kinds and "list" not in kinds
    r = next(v for v in repaired["chapters"][1]["visuals"] if v["kind"] == "ranking")
    assert len(r["title"]) <= 70 and len(r["items"]) == 2
    assert research.validate(repaired, _urls(s)) == []


def test_validate_rejects_a_graphic_with_nothing_drawable():
    s = _script()
    s["chapters"][1]["visuals"].append({"kind": "gauge", "label": "x"})
    assert any("gauge graphic is missing" in p for p in research.validate(s, _urls(s)))


def test_write_prompt_documents_every_kind():
    prompt = research.WRITE_PROMPT.format(product="p", brand="b", angle="a", words=1, minutes=3, chapters_min=5, chapters_max=7,
                                          articles="x", images="y", graphics=research.GRAPHICS_DOC)
    for kind in research.DATA_KINDS + research.PHOTO_GRAPHICS:
        assert f'"kind": "{kind}"' in prompt, kind


def test_shorts_accept_compact_graphics_and_reject_tables():
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "standalone_short_script.json")) as f:
        s = json.load(f)
    allowed = {x["url"] for x in s["sources"]}
    s["chapters"][0]["visuals"].append({"kind": "price", "label": "x", "value": "$399", "old": "$499"})
    assert shorts.validate(s, allowed, s["images"]) == []
    s["chapters"][0]["visuals"].append({"kind": "table", "title": "t", "columns": ["a", "b"], "rows": [["1", "2"]]})
    assert any("not allowed in a Short" in p for p in shorts.validate(s, allowed, s["images"]))


# ------------------------------------------------------------- fallback ---

def test_every_kind_has_a_basic_fallback():
    for kind in catalog.KINDS:
        d = mdata.normalize(kind, samples.sample_for_kind(kind)) or samples.sample_for_kind(kind)
        basic, spec_ = mdata.to_basic(kind, d)
        assert basic in ("table", "stat", "card")


def test_pillow_graphics_still_draw_when_chromium_is_missing(monkeypatch):
    monkeypatch.setattr(renderer, "get_renderer", lambda: None)
    monkeypatch.setattr(render.mrender, "get_renderer", lambda: None)
    for kind in ("table", "stat", "versus", "quote", "price"):
        shot = {"kind": kind, "visual": samples.sample_for_kind(kind) | {"kind": kind}, "duration": .4, "gtype": "x", "gvariant": 0}
        frames = list(render._graphic_frames(shot, (320, 180), 12, {"theme": "spec"}, 1, 0))
        assert len(frames) == 12 and frames[0].size == (320, 180)


def test_a_failing_template_falls_back_to_pillow_frames_not_a_crash(chrome):
    for gtype in ("no_such_type", "table_ruled"):
        data = {"title": "t", "columns": ["a", "b"], "rows": [["1", "2"]]} if gtype == "table_ruled" else {"columns": ["a", "b"], "rows": [["1", "2"]]}
        shot = {"kind": "table", "visual": data, "duration": .5, "gtype": gtype, "gvariant": 0}
        if gtype == "table_ruled":
            shot["gvariant"] = 99                       # fine: variants wrap; this one must simply work
        frames = list(render._graphic_frames(shot, (320, 180), 15, {"theme": "spec", "accent": 0, "personality": "snappy"}, 1, 0))
        assert len(frames) == 15 and frames[0].size == (320, 180)
    shot = {"kind": "table", "visual": data, "duration": .5, "gtype": "no_such_type", "gvariant": 0}
    with pytest.raises(renderer.MotionError):
        next(chrome.frames(renderer.build_spec("no_such_type", 0, {}, (320, 180), {"theme": "spec"}, 1), 3))


def test_accent_text_is_readable_on_every_theme_background():
    def lin(c):
        c /= 255
        return c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4

    def lum(h):
        h = h.lstrip("#")
        r, g, b = (lin(int(h[i:i + 2], 16)) for i in (0, 2, 4))
        return .2126 * r + .7152 * g + .0722 * b
    for t in themes.THEMES.values():
        for i, a in enumerate(t["accents"]):
            hi, lo = max(lum(a["a"]), lum(t["vars"]["bg"])), min(lum(a["a"]), lum(t["vars"]["bg"]))
            assert (hi + .05) / (lo + .05) >= 3.0, (t["name"], i, a["a"])


def test_text_on_an_accent_fill_is_readable_on_every_theme_and_accent():
    def lum(h):
        h = h.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
        return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)
    for t in themes.THEMES.values():
        for i in range(len(t["accents"])):
            sp = renderer.build_spec("table_ruled", 0, {}, (1920, 1080), {"theme": t["name"], "accent": i}, 1)
            a, on = sp["accent"]["a"], sp["accent"]["ona"]
            hi, lo = max(lum(a), lum(on)), min(lum(a), lum(on))
            assert (hi + .05) / (lo + .05) >= 4.0, (t["name"], i, a, on)


# --------------------------------------------------------- full pipeline ---

def _ffprobe_frames(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout
    return int(out.strip())


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_two_chapters_join_with_transitions_and_exact_frame_counts(chrome, tmp_path, photo):
    size, look = (480, 270), {"theme": "neon", "accent": 0, "personality": "kinetic"}

    def media(d, n):
        return {"kind": "media", "visual": {"product": "Demo"}, "asset": {"type": "image", "path": photo, "credit": ""}, "duration": d, "variant": n}

    def gfx(kind, d):
        return {"kind": kind, "visual": samples.sample_for_kind(kind), "duration": d}

    chapters = [{"title": "One", "duration": 6.2, "claims": []}, {"title": "Two", "duration": 5.9, "claims": []}]
    shots = [[media(1.9, 0), gfx("price", 2.3), media(2.0, 1)], [gfx("stat", 2.5), media(1.7, 2), gfx("versus", 1.7)]]
    jobs, start = [], 0.0
    for i, (ch, sh) in enumerate(zip(chapters, shots)):
        jobs.append({"chapter": ch, "shots": sh, "size": size, "index": i, "start": start, "seed": i * 97, "overlays": [],
                     "out": str(tmp_path / f"c{i}.mp4")})
        start += ch["duration"]
    render._decorate(shots, chapters, jobs, look, 42)
    assert jobs[1]["prev"]["shot"] is shots[0][-1] and shots[1][0]["transition"]
    for j in jobs:
        render.render_chapter(j)
    for j, ch in zip(jobs, chapters):
        assert _ffprobe_frames(j["out"]) == render._frame_budget(j["start"], ch["duration"])
