import random

from agent.explainer.render.timeline import BEAT_GAP, CHAPTER_GAP, FPS, build_timeline


def _durs(seed=1):
    r = random.Random(seed)
    return [[r.uniform(1.5, 14) for _ in range(r.randint(3, 8))] for _ in range(6)]


def test_beats_cover_whole_audio_without_gaps_or_overlaps():
    tl = build_timeline(_durs())
    beats = tl["beats"]
    assert beats[0]["start_frame"] == 0
    for a, b in zip(beats, beats[1:]):
        assert a["end_frame"] == b["start_frame"]          # no gap, no overlap
        assert a["end_frame"] > a["start_frame"]
    assert beats[-1]["end_frame"] == tl["total_frames"]
    assert sum(b["end_frame"] - b["start_frame"] for b in beats) == tl["total_frames"]


def test_audio_sits_inside_its_beat_and_gaps_are_respected():
    durs = _durs(2)
    tl = build_timeline(durs)
    beats = tl["beats"]
    for a, b in zip(beats, beats[1:]):
        audio_end = a["audio_start"] + a["audio_dur"]
        assert a["start_frame"] <= a["audio_start_frame"] < a["end_frame"]
        assert audio_end <= b["audio_start"] + 1e-9
        want = CHAPTER_GAP if b["chapter"] != a["chapter"] else BEAT_GAP
        gap = b["audio_start"] - audio_end
        assert want - 1e-6 <= gap < want + 1 / FPS + 1e-6
    last = beats[-1]
    assert last["end"] - (last["audio_start"] + last["audio_dur"]) >= 2.5 - 1 / FPS


def test_audio_starts_on_frame_boundaries():
    for b in build_timeline(_durs(3))["beats"]:
        assert abs(b["audio_start"] * FPS - round(b["audio_start"] * FPS)) < 1e-9
