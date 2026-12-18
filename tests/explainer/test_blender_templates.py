import json
import os
import subprocess

import pytest

from agent.explainer.blender import driver, registry

BLENDER = driver.blender_bin()
needs_blender = pytest.mark.skipif(not BLENDER, reason="Blender is not installed")


def test_registry_has_the_six_originals_and_at_least_six_new_templates():
    original = {"chip_hero", "chip_hero_alt", "wireframe", "quads_vs_tris", "chip_moat", "server_racks"}
    assert original <= set(registry.TEMPLATES)
    assert len(set(registry.TEMPLATES) - original) >= 6


def test_params_are_checked():
    assert registry.check_params("chip_hero", {}) == []
    assert registry.check_params("chip_hero", {"accent": "cyan", "variant": 2, "seed": 9}) == []
    assert registry.check_params("bar_towers", {"values": [1, 2, 3]}) == []
    assert registry.check_params("bar_towers", {"values": [1, 2]})
    assert registry.check_params("quads_vs_tris", {"left": "A VERY LONG LABEL INDEED"})
    assert registry.check_params("chip_hero", {"color": "red"})
    assert registry.check_params("nope", {})


def test_describe_lists_every_template():
    text = registry.describe()
    assert all(f'"{name}"' in text for name in registry.TEMPLATES)


def test_every_registered_template_has_a_builder():
    src = open(os.path.join(os.path.dirname(driver.__file__), "templates.py")).read()
    for name in registry.TEMPLATES:
        assert f'"{name}"' in src.split("BUILDERS = {")[1], name


@needs_blender
@pytest.mark.parametrize("name", sorted(registry.TEMPLATES))
def test_each_template_builds_and_renders_a_frame_in_background_mode(name, tmp_path):
    params = {"accent": "cyan", "variant": 1, "seed": 3}
    r = subprocess.run([BLENDER, "-b", "-P", driver.RUN, "--", name, str(tmp_path), "--params", json.dumps(params),
                        "--preview", "--frame", "20"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-500:]
    assert "Traceback" not in r.stdout + r.stderr, (r.stdout + r.stderr)[-800:]
    frames = [f for f in os.listdir(tmp_path) if f.endswith(".png")]
    assert len(frames) == 1 and os.path.getsize(tmp_path / frames[0]) > 5000


@needs_blender
def test_render_shot_encodes_an_mp4_and_skips_an_existing_one(tmp_path):
    out = str(tmp_path / "shot.mp4")
    driver.render_shot("wireframe", {}, out, draft=True, frames=6)
    assert os.path.getsize(out) > 1000 and not [f for f in os.listdir(tmp_path) if f != "shot.mp4"]
    mtime = os.path.getmtime(out)
    driver.render_shot("wireframe", {}, out, draft=True, frames=6)
    assert os.path.getmtime(out) == mtime
