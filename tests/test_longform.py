"""Long-form pipeline: script validation, shot planning, usage caps, graphics."""
import copy
import json
import os

import pytest

from agent.longform import graphics, render, research, usage

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "longform_sample_script.json")


@pytest.fixture
def script():
    with open(FIXTURE) as f:
        return json.load(f)


def _urls(s):
    return {x["url"] for x in s["sources"]}


def test_fixture_is_valid(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    assert research.validate(script, _urls(script)) == []


def test_invented_source_url_is_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][0]["claims"][0]["url"] = "https://example.com/made-up"
    problems = research.validate(script, _urls(script))
    assert any("not a provided article URL" in p for p in problems)


def test_bad_status_and_table_shape_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][0]["claims"][0]["status"] = "probably"
    table = next(v for v in script["chapters"][1]["visuals"] if v["kind"] == "table")
    table["rows"][0].append("extra cell")
    problems = research.validate(script, _urls(script))
    assert any("status" in p for p in problems)
    assert any("table needs" in p for p in problems)


def test_word_budget_enforced(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "12")
    assert any("words" in p for p in research.validate(script, _urls(script)))


def test_markup_in_narration_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][2]["narration"] += " **Narrator:** (pause)"
    assert any("markup" in p for p in research.validate(script, _urls(script)))


@pytest.mark.parametrize("seconds", [8.0, 31.7, 75.25, 140.0])
def test_plan_covers_chapter_exactly(script, seconds):
    ch = copy.deepcopy(script["chapters"][1])
    for v in ch["visuals"]:
        if v["kind"] not in ("table", "stat"):
            v["asset"] = {"type": "image", "path": "x.jpg", "credit": "c"}
    ch["duration"] = seconds
    shots = render.plan_chapter(ch, 1)
    assert sum(s["duration"] for s in shots) == pytest.approx(seconds)
    assert all(s["duration"] > 0 for s in shots)
    media = [s for s in shots if s["kind"] == "media"]
    assert all(s["duration"] <= render.MAX_MEDIA_SHOT + 1e-6 for s in media)


def test_graphics_only_chapter_is_stretched(script):
    ch = {"title": "t", "duration": 20.0, "visuals": [{"kind": "stat", "value": "1", "label": "x"}]}
    shots = render.plan_chapter(ch, 0)
    assert sum(s["duration"] for s in shots) == pytest.approx(20.0)


def test_chapter_badge_uses_least_certain_claim(script):
    status, source = render.chapter_status(script["chapters"][3])
    assert status == "rumor"


def test_caption_chunks_tile_the_speech():
    chunks = render._caption_chunks("one two three four five six seven eight nine", 5.0)
    assert chunks[0]["start"] == 0
    for a, b in zip(chunks, chunks[1:]):
        assert a["end"] == pytest.approx(b["start"])
    assert chunks[-1]["end"] == pytest.approx(5.0 - 0.35)


def test_usage_caps(tmp_path, monkeypatch):
    monkeypatch.setattr(usage, "PATH", str(tmp_path / "u.json"))
    monkeypatch.setitem(usage.CAPS, "pexels", 2)
    usage.take("pexels")
    usage.take("pexels")
    with pytest.raises(usage.CapReached):
        usage.take("pexels")
    assert usage.used("pexels") == 2
    assert usage.remaining("pexels") == 0


def test_counter_keeps_format():
    assert graphics._counted("$399", 1.0) == "$399"
    assert graphics._counted("1,200 nits", 0.5) == "600 nits"
    assert graphics._counted("12.23mm", 1.0) == "12.23mm"
    assert graphics._counted("Gen 2", 1.0) == "Gen 2"


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
def test_graphics_emit_exact_frame_counts(size):
    spec = {"title": "T", "columns": ["A", "B", "C"], "rows": [["1", "2", "3"]]}
    assert sum(1 for _ in graphics.table_frames(spec, 0.5, size)) == 15
    assert sum(1 for _ in graphics.stat_frames({"value": "$5", "label": "x"}, 0.4, size)) == 12
    assert sum(1 for _ in graphics.title_frames(2, "Hello", 0.3, size)) == 9


def test_description_has_chapters_sources_and_disclaimer(script):
    meta = [{"title": c["title"], "start": i * 40.0} for i, c in enumerate(script["chapters"])]
    text = render.description(script, meta, ["AI concept render (Pollinations)"])
    assert "0:00 " in text and "0:40 " in text
    assert script["sources"][0]["url"] in text
    assert "CONCEPT RENDER" in text


def test_download_stops_asking_a_host_after_refusal(monkeypatch, tmp_path):
    import requests
    from agent.longform import media

    calls = []

    class Resp:
        status_code = 429

        def raise_for_status(self):
            raise requests.HTTPError("429", response=self)

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers["User-Agent"]))
        return Resp()

    monkeypatch.setattr(media.requests, "get", fake_get)
    monkeypatch.setattr(media, "HOST_SPACING", 0)
    monkeypatch.setattr(media, "_host_refused", set())
    monkeypatch.setattr(media, "_url_failed", set())
    a = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1280px-X.jpg"
    b = "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Y.jpg/1280px-Y.jpg"
    assert media._download(a, str(tmp_path / "a.jpg")) is None
    assert media._download(b, str(tmp_path / "b.jpg")) is None
    assert len(calls) == 1                      # host left alone after the 429
    assert calls[0][1].startswith("TechVideoAgent/")  # honest agent, not a browser
