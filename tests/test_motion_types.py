"""Graphic types: catalog breadth, every type x variant x size on sample and edge-case data (1 item, long labels,
big numbers, negatives, units), no JS errors, no text off the page, no clipped text, every scale fits its data."""
import hashlib

import pytest
from PIL import Image

pytest.importorskip("numpy")

from agent.longform.motion import catalog, data as mdata, renderer, samples  # noqa: E402

SIZES = [(1920, 1080), (1080, 1920)]
NEW_TYPES = ["score_ring", "gauge_bar", "bars_horizontal", "rank_ladder", "versus_split", "price_compare", "stat_counter",
             "list_stripes", "timeline_vertical", "share_waffle", "share_treemap", "line_area"]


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


def spec(typ, variant, size, data, theme="spec", pers="snappy"):
    return renderer.build_spec(typ, variant, data, size, {"theme": theme, "accent": 0, "personality": pers}, 4.0)


def sample(kind, photo):
    d = samples.sample_for_kind(kind)
    if kind == "callouts":
        d["photo"] = "file://" + photo
    return d


def problems(a):
    return {k: a[k][:3] for k in ("overflow", "offscreen", "checks", "errors") if a.get(k)}


def test_catalog_has_forty_types_with_three_layouts_each():
    assert len(catalog.TYPES) >= 40
    assert all(n >= 3 for _, n, _ in catalog.TYPES.values())
    for t in NEW_TYPES:
        assert t in catalog.TYPES
    for kind in catalog.KINDS:
        assert catalog.types_for(kind), kind


def test_every_kind_has_edge_cases():
    for kind in set(catalog.KINDS) - {"card"}:
        assert samples.edge_cases(kind), kind


def test_edge_cases_survive_the_normalizer_or_are_dropped_cleanly():
    for kind in set(catalog.KINDS) - {"title"}:
        for name, raw in samples.edge_cases(kind):
            mdata.normalize(kind, raw)       # never raises


def test_registry_matches_the_catalog(chrome):
    page, _, _ = chrome._page(SIZES[0])
    assert page.evaluate("() => __types()") == {t: n for t, (_, n, _) in catalog.TYPES.items()}


@pytest.mark.parametrize("size", SIZES)
def test_samples_are_clean_and_the_three_layouts_differ(chrome, photo, size):
    bad, same = [], []
    for typ, (kind, nv, _) in catalog.TYPES.items():
        d = sample(kind, photo)
        shots = []
        for v in range(nv):
            s = spec(typ, v, size, d)
            a = chrome.audit(s)
            if problems(a):
                bad.append((typ, v, problems(a)))
            shots.append(hashlib.md5(chrome.still(s).resize((96, 54)).tobytes()).hexdigest())
        if len(set(shots)) < nv:
            same.append(typ)
    assert not bad, bad[:6]
    assert not same, same


@pytest.mark.parametrize("size", SIZES)
def test_edge_case_data_never_breaks_a_layout(chrome, photo, size):
    bad = []
    for typ, (kind, nv, _) in catalog.TYPES.items():
        for name, raw in samples.edge_cases("title" if kind == "title" else kind):
            d = mdata.normalize(kind, raw) if kind != "title" else raw
            if d is None:
                d = raw if name == "one" else None      # the normalizer drops it; a single item must still not crash a template
            if d is None:
                continue
            if kind == "callouts":
                d = dict(d, photo="file://" + photo)
            for v in range(nv):
                try:
                    a = chrome.audit(spec(typ, v, size, d, theme="warm"))
                except Exception as e:  # noqa: BLE001
                    bad.append((typ, v, name, str(e)[:120]))
                    continue
                if problems(a):
                    bad.append((typ, v, name, problems(a)))
    assert not bad, (len(bad), bad[:10])


def test_new_types_render_in_other_themes(chrome, photo):
    bad = []
    for theme in ("editorial", "terminal", "swiss", "neon"):
        for typ in NEW_TYPES:
            kind = catalog.TYPES[typ][0]
            for v in range(3):
                for size in SIZES:
                    a = chrome.audit(spec(typ, v, size, sample(kind, photo), theme=theme, pers="kinetic"))
                    if problems(a):
                        bad.append((theme, typ, v, size, problems(a)))
    assert not bad, bad[:8]


def test_bars_that_cannot_show_a_negative_reject_it_and_zero_based_charts_keep_it():
    assert mdata.normalize("ranking", {"items": [{"name": "a", "value": "-5"}, {"name": "b", "value": "12"}]}) is None
    assert mdata.normalize("versus", {"names": ["A", "B"], "items": [{"label": "x", "a": "-4", "b": "12"}]}) is None
    assert mdata.normalize("bars", {"points": [{"label": "a", "value": "-5"}, {"label": "b", "value": "12"}]}) is not None


def test_zero_based_bars_hang_below_the_axis_for_negative_values(chrome):
    d = {"unit": "%", "points": [{"label": "a", "value": "-5"}, {"label": "b", "value": "10"}, {"label": "c", "value": "-12"}]}
    for typ in ("bars_columns", "bars_lollipop", "bars_horizontal"):
        for v in range(3):
            a = chrome.audit(spec(typ, v, SIZES[0], d))
            assert not problems(a), (typ, v, problems(a))
