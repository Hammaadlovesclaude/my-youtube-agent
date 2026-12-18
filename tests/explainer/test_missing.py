import numpy as np

from agent.explainer.render import compose
from agent.explainer.render.timeline import build_timeline


def _plan(tmp_path, visual, typ="photo"):
    tl = build_timeline([[2.0]])
    b = tl["beats"][0]
    b.update(visual=visual, chapter_title="T", chapter_first=True, offset_frac=0.0, say="x")
    tl.update(W=480, H=270, draft=True, assets_dir=str(tmp_path), n_chapters=1)
    return tl


def _frame(tmp_path, visual):
    plan = _plan(tmp_path, visual)
    ctx = compose.Ctx(plan, tmp_path)
    st = compose.BeatState(ctx, plan["beats"][0])
    return st, st.frame(15, 0.5)


def test_missing_photo_renders_red_missing_frame(tmp_path):
    st, f = _frame(tmp_path, {"type": "photo", "asset": "nope", "lower_third": "Name, role"})
    assert st.missing == "nope"
    assert f.shape == (270, 480, 3)
    red = (f[..., 0] > 180) & (f[..., 1] < 120)
    assert red.sum() > 50


def test_missing_video_with_label_does_not_crash(tmp_path):
    st, f = _frame(tmp_path, {"type": "blender", "asset": "nope", "label": "Illustration"})
    assert st.missing == "nope" and f.shape == (270, 480, 3)


def test_warning_is_printed(tmp_path, capsys):
    from agent.explainer.render import build
    build.warn_missing(_plan(tmp_path, {"type": "gemini", "asset": "ghost"}))
    assert "missing asset 'ghost'" in capsys.readouterr().out


def test_whip_keeps_shape_and_blurs():
    a = np.zeros((20, 100, 3), np.uint8)
    a[:, 40:60] = 255
    w = compose.whip(a, 10, 4)
    assert w.shape == a.shape and 0 < w[:, 50 + 10, 0].mean() <= 255
    assert (w[:, :, 0] > 0).sum() > (a[:, :, 0] > 0).sum()
