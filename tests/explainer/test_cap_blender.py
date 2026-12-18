from agent.explainer import schema
from agent.explainer.blender import registry


def _edl(n):
    tpl = sorted(registry.TEMPLATES)
    return {"chapters": [{"title": "c", "beats": [
        {"say": f"In {1990 + i}, the company sold {i + 1} million chips.",
         "visual": {"type": "blender", "template": tpl[i % len(tpl)]}} for i in range(n)]}]}


def test_extra_3d_beats_become_motion_graphics():
    edl = _edl(12)
    assert schema.cap_blender(edl) == 12 - schema.BLENDER_MAX_BEATS
    vs = [b["visual"] for b in schema.beats(edl)]
    assert sum(v["type"] == "blender" for v in vs) == schema.BLENDER_MAX_BEATS
    assert all(v["type"] == "mg" for v in vs[schema.BLENDER_MAX_BEATS:])


def test_within_limits_untouched():
    edl = _edl(3)
    assert schema.cap_blender(edl) == 0
