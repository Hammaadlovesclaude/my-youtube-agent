import shutil
import subprocess

import numpy as np
import pytest

from agent.explainer.render.media import (MIN_SPEED, SECOND_USE_OFFSET, Clip, first_use_offsets, pingpong, plan_speed,
                   source_time)


def test_pingpong_triangle():
    assert pingpong(0, 4) == 0
    assert pingpong(3, 4) == 3
    assert pingpong(5, 4) == 3
    assert pingpong(8, 4) == 0
    assert pingpong(9, 4) == 1


def test_longer_clip_is_trimmed_at_normal_speed():
    assert plan_speed(10, 4) == 1.0
    assert source_time(3.5, 10, 4) == pytest.approx(3.5)
    assert plan_speed(10, 4, offset=5) == 1.0


def test_shorter_clip_is_slowed_but_not_below_floor():
    assert plan_speed(4, 5) == pytest.approx(0.8)
    assert plan_speed(2, 10) == MIN_SPEED
    # slowed just enough to cover the beat: last frame reached at beat end
    assert source_time(5.0, 4, 5) == pytest.approx(4.0)


def test_floor_speed_then_pingpong_holds_the_loop():
    # 2 s clip, 10 s beat -> 0.6x, goes forward then back repeatedly, never leaves [0, 2]
    for i in range(0, 301):
        t = i / 30
        s = source_time(t, 2, 10)
        assert -1e-9 <= s <= 2 + 1e-9
    assert source_time(2 / 0.6 + 0.5, 2, 10) < 2        # already coming back
    # continuous: no jumps between frames
    pos = [source_time(i / 30, 2, 10) for i in range(301)]
    assert max(abs(a - b) for a, b in zip(pos, pos[1:])) <= 0.6 / 30 + 1e-9


def test_second_use_starts_from_a_different_offset():
    offs = first_use_offsets([("blender", "a"), ("mg", None), ("blender", "b"), ("blender", "a"), ("photo", "a")])
    assert offs[0] == 0.0 and offs[2] == 0.0
    assert offs[3] == SECOND_USE_OFFSET
    assert offs[1] == 0.0 and offs[4] == 0.0
    assert source_time(0, 8, 3, offset=4.0) == pytest.approx(4.0)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    d = tmp_path_factory.mktemp("clip")
    p = d / "t.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=2",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return Clip(p, 320, 180, d / "cache")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_clip_frames_are_cover_cropped_and_blend_when_slowed(clip):
    f = clip.frame_at(0.5)
    assert f.shape == (180, 320, 3)
    a = clip.frame_at(0.5, blend=True)
    b = clip.frame_at(0.5 + 0.5 / clip.fps, blend=True)
    assert a.shape == b.shape
    assert not np.array_equal(clip.frame_at(0.0), clip.frame_at(1.5))
