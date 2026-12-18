from agent.explainer import schema, shots


def test_a_failed_shot_becomes_a_motion_graphic_and_the_rest_still_render(edl, tmp_path):
    schema.normalize(edl)
    rendered = []

    def render(template, params, out, draft):
        if template == "neural_net":
            raise RuntimeError("Blender crashed")
        rendered.append(out)
    log = shots.render_all(edl, str(tmp_path), True, render)
    assert len(log) == 1 and "neural_net_1" in log[0]
    flat = schema.beats(edl)
    assert not any(b["visual"].get("template") == "neural_net" for b in flat)
    assert len(rendered) == 7
    for a, b in zip(flat, flat[1:]):
        assert schema.visual_key(a["visual"]) != schema.visual_key(b["visual"])
