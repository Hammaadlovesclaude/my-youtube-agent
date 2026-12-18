import json
from pathlib import Path

import numpy as np
import pytest

from agent.explainer.render.design import Canvas
from agent.explainer.render.mg import KINDS, render_mg

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "explainer" / "nvidia_edl.json"
REQUIRED = {"big_number", "strike_list", "title_card", "name_cards", "quote", "date_stamp", "word_morph", "headline",
            "people_grid", "counter", "dot_survivors", "cpu_vs_gpu", "pixel_fill", "swap", "code_typing", "flywheel",
            "bars", "milestones", "donut", "recap", "end_card"}


def edl_samples():
    d = json.load(open(FIXTURE))
    out = {}
    for ch in d["chapters"]:
        for b in ch["beats"]:
            v = b["visual"]
            if v["type"] == "mg":
                out.setdefault(v["kind"], v)
    return out


SAMPLES = edl_samples()


def test_every_required_kind_is_implemented_and_sampled():
    assert REQUIRED <= set(KINDS)
    assert REQUIRED <= set(SAMPLES)


@pytest.mark.parametrize("kind", sorted(REQUIRED))
def test_kind_renders_at_start_mid_end(kind):
    dur = 6.0
    frames = []
    for t in (0.0, dur / 2, dur - 1 / 30):
        C = Canvas(1920, 1080)
        render_mg(C, SAMPLES[kind], t, dur)
        a = C.to_array()
        assert a.shape == (1080, 1920, 3) and a.dtype == np.uint8
        frames.append(a)
    assert not np.array_equal(frames[1], frames[2]) or kind in ()   # keeps moving
    assert np.abs(frames[1].astype(int) - frames[0].astype(int)).sum() > 0


@pytest.mark.parametrize("kind", sorted(REQUIRED))
def test_kind_renders_in_draft_size_and_short_beats(kind):
    C = Canvas(960, 540)
    render_mg(C, SAMPLES[kind], 0.5, 1.0)
    assert C.to_array().shape == (540, 960, 3)


@pytest.mark.parametrize("kind", sorted(REQUIRED))
def test_nothing_is_static_after_the_intro(kind):
    a = Canvas(960, 540)
    b = Canvas(960, 540)
    render_mg(a, SAMPLES[kind], 3.0, 8.0)
    render_mg(b, SAMPLES[kind], 3.4, 8.0)
    assert not np.array_equal(a.to_array(), b.to_array())


def test_unknown_kind_does_not_crash():
    C = Canvas(960, 540)
    render_mg(C, {"type": "mg", "kind": "nope"}, 0.3, 2)
