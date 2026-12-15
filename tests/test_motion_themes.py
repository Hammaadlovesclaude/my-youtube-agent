"""Themes: accent sets, contrast, day-to-day rotation, look and furniture placement."""
import colorsys
import datetime

import pytest

np = pytest.importorskip("numpy")

from agent.longform.motion import catalog, renderer, samples, themes  # noqa: E402

SIZES = [(1920, 1080), (1080, 1920)]


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _lum(h):
    f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    r, g, b = (f(c) for c in _rgb(h))
    return .2126 * r + .7152 * g + .0722 * b


def _contrast(a, b):
    hi, lo = max(_lum(a), _lum(b)), min(_lum(a), _lum(b))
    return (hi + .05) / (lo + .05)


def _vars(theme, i):
    return {**theme["vars"], **theme["accents"][i]}


def test_every_theme_has_four_or_more_accent_sets():
    assert len(themes.THEMES) == 16
    for t in themes.THEMES.values():
        assert len(t["accents"]) >= 4, t["name"]
        assert len(t["accents"]) % 7, t["name"]      # STRIDE is 7: 7 or 14 sets would never rotate
        keys = [(a["a"], a["b"]) for a in t["accents"]]
        assert len(set(keys)) == len(keys), t["name"]


def test_accent_and_text_colours_read_on_every_background():
    bad = []
    for t in themes.THEMES.values():
        for i in range(len(t["accents"])):
            v = _vars(t, i)
            for k, need in (("a", 4.5), ("b", 4.5), ("ink", 7), ("mute", 4.5)):
                if _contrast(v[k], v["bg"]) < need:
                    bad.append((t["name"], i, k, v[k], round(_contrast(v[k], v["bg"]), 2)))
            if v["a"].lower() == v["b"].lower():
                bad.append((t["name"], i, "a==b"))
            sp = renderer.build_spec("table_ruled", 0, {}, (1920, 1080), {"theme": t["name"], "accent": i}, 1)
            if _contrast(sp["accent"]["a"], sp["accent"]["ona"]) < 4.5:
                bad.append((t["name"], i, "on-accent text"))
    assert not bad, bad


def test_no_beige_cream_or_purple():
    for t in themes.THEMES.values():
        for i in range(len(t["accents"])):
            v = _vars(t, i)
            for k in ("bg", "bg2", "panel", "a", "b", "c"):
                col = v[k]
                if not col.startswith("#") or len(col) != 7:
                    continue
                h, s, val = colorsys.rgb_to_hsv(*_rgb(col))
                h *= 360
                if k in ("bg", "bg2", "panel") and val > .6 and .06 < s < .5:
                    assert not (20 <= h <= 65), (t["name"], k, col, "cream/beige")
                if k in ("a", "b") and s > .3 and val > .25:
                    assert not (255 <= h <= 305), (t["name"], i, k, col, "purple")


def test_themes_are_visually_distinct():
    sigs = [(t["vars"]["fh"], t["vars"]["bg"], t["furn"]) for t in themes.THEMES.values()]
    assert len(set(s[2] for s in sigs)) == 16
    assert len(set(s[:2] for s in sigs)) == 16
    assert len({t["vars"]["fh"] for t in themes.THEMES.values()}) >= 12


def test_consecutive_days_differ_and_accents_rotate_over_90_days():
    start = datetime.date(2026, 12, 15)
    for slot in (0, 1, 2):
        looks = [themes.pick_look(start + datetime.timedelta(i), slot) for i in range(90)]
        for a, b in zip(looks, looks[1:]):
            assert a["theme"] != b["theme"] and a["personality"] != b["personality"], (a, b)
        seen = {}
        for lk in looks:
            seen.setdefault(lk["theme"], []).append(lk["accent"])
        assert len(seen) >= 15
        for name, acc in seen.items():
            assert all(x != y for x, y in zip(acc, acc[1:])), (name, acc)
            assert all(0 <= x < len(themes.THEMES[name]["accents"]) for x in acc)


def test_unknown_forced_theme_is_ignored(monkeypatch):
    monkeypatch.setenv("LONGFORM_THEME", "nope")
    assert themes.pick_look(datetime.date(2026, 12, 15))["theme"] in themes.THEMES


@pytest.fixture(scope="module")
def chrome():
    if not renderer.enabled():
        pytest.skip("playwright is not installed")
    r = renderer.get_renderer()
    if r is None:
        pytest.skip("Chromium is not available")
    return r


FURNITURE_JS = """() => {
  const W = window.C.W, H = window.C.H, B = window.C.box, out = [];
  const bug = document.querySelector('.fx .bug').getBoundingClientRect();
  const items = [...document.querySelectorAll('.fx > *')].filter(e => !e.classList.contains('bug') && !e.dataset.layer)
    .map(e => ({ e, r: e.getBoundingClientRect() })).filter(o => o.r.width * o.r.height < .12 * W * H);
  const hit = (a, b, pad) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > pad && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > pad;
  const content = { left: B.x, top: B.y, right: B.x + B.w, bottom: B.y + B.h };
  for (const { e, r } of items) {
    const tag = (e.className || e.tagName) + ':' + (e.textContent || '').slice(0, 20);
    if (hit(r, content, 1)) out.push('content ' + tag);
    if (hit(r, bug, 1)) out.push('bug ' + tag);
    if (r.right > W + 1 && r.left > W) continue;
  }
  const labels = items.filter(o => o.e.textContent.trim());
  for (let i = 0; i < labels.length; i++) for (let j = i + 1; j < labels.length; j++) if (hit(labels[i].r, labels[j].r, 1)) out.push('labels ' + labels[i].e.textContent + ' x ' + labels[j].e.textContent);
  // a label must not sit on a rule or other furniture
  for (const l of labels) for (const o of items) if (o !== l && !o.e.textContent.trim() && o.r.width * o.r.height < .02 * W * H && hit(l.r, o.r, 1.5) && !o.e.contains(l.e) && !(o.r.left <= l.r.left && o.r.top <= l.r.top && o.r.right >= l.r.right && o.r.bottom >= l.r.bottom)) out.push('label on ' + (o.e.className || 'box') + ': ' + l.e.textContent);
  return out;
}"""


@pytest.mark.parametrize("size", SIZES)
def test_furniture_never_collides_with_content_or_the_brand_bug(chrome, size):
    bad = {}
    for name in themes.THEME_ORDER:
        sp = renderer.build_spec("stat_giant", 0, samples.sample_for_kind("stat"), size, {"theme": name, "accent": 0}, 4)
        page, _cdp, _info = chrome.mount(sp)
        res = page.evaluate(FURNITURE_JS)
        if res:
            bad[name] = res
    assert not bad, bad


def test_review_look_for_every_theme_has_no_layout_problems(chrome):
    for name in themes.THEME_ORDER:
        for i in (0, 3):
            kind = "table"
            typ = [t for t, v in catalog.TYPES.items() if v[0] == kind][0]
            a = chrome.audit(renderer.build_spec(typ, 0, samples.sample_for_kind(kind), (1920, 1080), {"theme": name, "accent": i}, 4))
            assert not (a["overflow"] or a["offscreen"] or a["errors"]), (name, i, a)
