import os
"""Transitions: count, exact endpoints, directions, both sizes, speed, and personality weighting."""
import time

import pytest
from PIL import Image

np = pytest.importorskip("numpy")

from agent.longform.motion import planner, themes, transitions  # noqa: E402

SIZES = [(1920, 1080), (1080, 1920)]
ACCENT = (0, 255, 0)


def _ctx(d=0, shape="hex"):
    return {"accent": ACCENT, "ink": (240, 240, 240), "shape": shape, "dir": d, "seed": 7}


def _solid(size, col):
    return Image.new("RGB", size, col)


def _textured(size, seed):
    rnd = np.random.RandomState(seed)
    return Image.fromarray(rnd.randint(0, 255, (size[1], size[0], 3)).astype(np.uint8))


def test_at_least_24_transitions_and_all_registered():
    assert len(transitions.NAMES) >= 24
    assert set(transitions.DIRECTIONAL) <= set(transitions.NAMES)
    assert set(planner.DURATIONS) == set(transitions.NAMES)
    for n in ("luma_wipe", "iris_close", "venetian", "page_slide", "zoom_blur_punch", "light_leak"):
        assert n in transitions.NAMES


@pytest.mark.parametrize("style", transitions.NAMES)
def test_endpoints_are_exactly_a_and_b(style):
    a, b = _textured((320, 180), 1), _textured((320, 180), 2)
    assert transitions.blend(style, a, b, 0.0, _ctx()).tobytes() == a.tobytes()
    assert transitions.blend(style, a, b, 1.0, _ctx()).tobytes() == b.tobytes()
    assert transitions.blend(style, a, b, -3, _ctx()).tobytes() == a.tobytes()
    assert transitions.blend(style, a, b, 7, _ctx()).tobytes() == b.tobytes()


@pytest.mark.parametrize("style", transitions.NAMES)
@pytest.mark.parametrize("d", range(4))
@pytest.mark.parametrize("size", [(320, 180), (180, 320)])
def test_every_direction_and_size_gives_a_valid_moving_frame(style, d, size):
    a, b = _textured(size, 1), _textured(size, 2)
    frames = [transitions.blend(style, a, b, p, _ctx(d)) for p in (.2, .4, .6, .8)]
    assert all(f.size == size and f.mode == "RGB" for f in frames)
    assert len({f.tobytes() for f in frames}) >= 3


@pytest.mark.parametrize("style", sorted(transitions.DIRECTIONAL))
def test_directional_styles_bring_b_in_from_the_travel_side(style):
    """dir 0 = travel left (b arrives from the right), 1 right, 2 up, 3 down."""
    size = (640, 360)
    a, b = _solid(size, (255, 0, 0)), _solid(size, (0, 0, 255))
    for d, (ax, sign) in enumerate([(0, 1), (0, -1), (1, 1), (1, -1)]):
        found = []
        for p in (.4, .5, .6):
            f = np.asarray(transitions.blend(style, a, b, p, _ctx(d))).astype(int)
            isb = (f[..., 2] > f[..., 0] + 60) & (f[..., 1] < 100)
            if isb.sum() < 50:
                continue
            ys, xs = np.nonzero(isb)
            cx, cy = xs.mean() / size[0], ys.mean() / size[1]
            found.append(((cx, cy)[ax] - .5) * sign)
        assert found, f"{style} dir {d}: no incoming pixels seen"
        assert np.mean(found) > .03, f"{style} dir {d}: incoming shot is on the wrong side ({found})"


@pytest.mark.parametrize("size", SIZES)
def test_every_transition_is_fast_enough_at_full_size(size):
    a, b = _textured(size, 5), _textured(size, 6)
    slow = {}
    for style in transitions.NAMES:
        worst = 0.0
        for p in (.25, .5, .75):
            t0 = time.perf_counter()
            transitions.blend(style, a, b, p, _ctx(1))
            worst = max(worst, time.perf_counter() - t0)
        if worst > (.25 if os.getenv("CI") else .08):   # 40 ms target; shared CI runners are far noisier
            slow[style] = round(worst * 1000)
    assert not slow, slow


def test_personality_weighting_is_reproducible_and_still_rotates():
    def run(pers, seed):
        shots = [{"kind": "media" if i % 2 == 0 else "table", "visual": {}, "duration": 3.0} for i in range(240)]
        planner.decorate([shots], {"theme": "spec", "accent": 0, "personality": pers}, seed)
        return [s["transition"]["style"] for s in shots[1:]]
    for pers, fav in planner.FAVOURS.items():
        a = run(pers, 11)
        assert a == run(pers, 11) and a != run(pers, 12)
        share = sum(s in fav for s in a) / len(a)
        assert share > len(fav) / len(transitions.NAMES) * 1.8, (pers, share)     # clearly favoured...
        assert len(set(a)) >= len(transitions.NAMES) - 2                          # ...but everything still appears
        assert all(x != y for x, y in zip(a, a[1:]))


def test_personalities_have_distinct_weightings_and_known_names():
    assert set(planner.FAVOURS) == set(themes.PERSONALITIES)
    assert len({frozenset(v) for v in planner.FAVOURS.values()}) == len(themes.PERSONALITIES)
    for fav in planner.FAVOURS.values():
        assert fav <= set(transitions.NAMES)
    assert {"block_wipe", "shutter", "bars_stagger"} <= planner.FAVOURS["mechanical"]
    assert {"dissolve", "zoom_through", "light_leak"} <= planner.FAVOURS["cinematic"]
    assert {"glitch", "rgb_split", "pixelate"} <= planner.FAVOURS["glitch"]
