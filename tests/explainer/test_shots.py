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


def test_more_than_six_shots_are_capped_and_the_extras_become_motion_graphics(edl, tmp_path):
    flat = schema.beats(edl)
    spare = [b for b in flat if b["visual"]["type"] == "mg" and b["visual"]["kind"] in ("quote", "date_stamp", "swap", "headline", "name_cards")]
    for b, t in zip(spare[:2], ("robot_arm", "globe_network")):
        b["visual"] = {"type": "blender", "template": t, "params": {}, "asset": f"{t}_9"}
    assert sum(1 for b in flat if b["visual"]["type"] == "blender") == 10    # render_all caps it even without normalize
    rendered = []
    log = shots.render_all(edl, str(tmp_path), True, lambda t, p, out, d: rendered.append(t))
    assert len(rendered) == shots.MAX_SHOTS == 8 and len(log) == 2 and "more than 8" in log[0]
    assert sum(1 for b in flat if b["visual"]["type"] == "blender") == 8
