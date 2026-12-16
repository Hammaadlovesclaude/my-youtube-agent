"""Shorts about the long-form story are written as Shorts of their own, not sliced chapters (agent/longform/main.py)."""
import json
import os
from types import SimpleNamespace

from agent.longform import main, render, shorts

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "weak_hooks_2026-12-16.json")


def _script():
    with open(FIXTURE) as f:
        s = json.load(f)
    for n, ch in enumerate(s["chapters"]):
        ch.update(title=f"Chapter {n}", short_title=f"Razr Flex 2027 fact {n}", duration=40, visuals=[])
    s["brand"] = "Motorola"
    return s


def test_each_clip_is_written_from_its_chapter_fact(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(main, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(shorts, "write_script", lambda story, arts: asked.append(story) or
                        {"title": f"T {len(asked)}", "chapters": [{"narration": "x", "visuals": []}]})
    monkeypatch.setattr(shorts, "produce", lambda s, work, slot=1: {"path": os.path.join(work, "short.mp4"),
                                                                    "duration": 45, "credits": [], "music": []})
    made = main._clip_shorts(_script(), [{"url": "u"}], {}, SimpleNamespace(shorts=2, no_upload=False))
    assert len(made) == 2 and all(m["script"]["title"].startswith("T ") for m in made)
    assert all(a["product"] == "Razr Flex 2027" and a["angle"].startswith("Razr Flex 2027 fact") for a in asked)
    assert asked[0]["angle"] != asked[1]["angle"]


def test_a_clip_that_cannot_be_written_is_skipped_not_sliced(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(shorts, "write_script", lambda *a: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(render, "render_short", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sliced")))
    assert main._clip_shorts(_script(), [{"url": "u"}], {}, SimpleNamespace(shorts=2, no_upload=False)) == []
