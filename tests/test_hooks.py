"""Opening-line checks (agent/longform/hooks.py), pinned on the real 2026-12-16 Razr Flex script."""
import json
import os

from agent.longform import hooks, render

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "weak_hooks_2026-12-16.json")


def _script():
    with open(FIXTURE) as f:
        return json.load(f)


def test_real_weak_script_is_flagged_in_every_short_chapter():
    found = hooks.chapter_problems(_script())
    for n in range(4):
        assert any(p.startswith(f"chapter {n} ") for p in found), n
    assert not any(p.startswith("chapter 4 ") for p in found)   # the verdict is never a Short


def test_connectors_and_filler_are_rejected():
    for line in ("Let us talk about the footprint.", "Of course, the Razr Flex 2027 is pricey.",
                 "So the Razr Flex 2027 is wide.", "Did you know the iPhone 20 costs $999?",
                 "Underneath that exterior sits a 165Hz screen."):
        assert hooks.problems(line + " More text follows here.", "Razr Flex 2027"), line


def test_specific_short_hook_passes():
    assert hooks.problems("The Razr Flex 2027 costs 1,799 euros. That is a lot.", "Razr Flex 2027") == []
    assert hooks.problems("Motorola's wide foldable lands January 6.", "Razr Flex 2027") == []


def test_vague_or_long_hooks_fail():
    assert hooks.problems("Foldables are getting wider, and Motorola is ready to make a statement.", "Razr Flex 2027")
    long = "The Razr Flex 2027 " + "really " * 15 + "costs a lot."
    assert hooks.problems(long, "Razr Flex 2027")


def test_short_picker_prefers_chapters_that_open_on_a_hook():
    s = _script()
    s["chapters"][2]["narration"] = "The Razr Flex 2027 runs at 165Hz. " + s["chapters"][2]["narration"]
    for ch in s["chapters"]:
        ch.update(duration=40, visuals=[])
    assert render.pick_short_chapters(s, count=1) == [2]


# ------------------------------------------------ the write_script retry ---

from tests import test_motion_script as tms  # noqa: E402  (reuses its long-form fixture and fakes)
from agent.longform import research  # noqa: E402


def _weak(s):
    s["chapters"][0]["narration"] = "So, here is something odd. " + s["chapters"][0]["narration"]
    return s


def test_weak_hooks_are_retried_and_a_fixed_script_wins(monkeypatch):
    def replies(s):
        weak = _weak(tms.copy.deepcopy(s))
        return [weak, s]
    story, arts, seen, s = tms._long_run(monkeypatch, replies)
    monkeypatch.setattr(hooks, "chapter_problems", lambda sc: ["chapter 0 weak"]
                        if sc["chapters"][0]["narration"].startswith("So,") else [])
    out = research.write_script(story, arts)
    assert len(seen) == 2 and "chapter 0 weak" in seen[1]
    assert not out["chapters"][0]["narration"].startswith("So,")


def test_weak_hooks_never_cost_the_upload(monkeypatch):
    def replies(s):
        weak = _weak(tms.copy.deepcopy(s))
        return [weak, {}, {}]                     # the retries come back broken
    story, arts, seen, s = tms._long_run(monkeypatch, replies)
    monkeypatch.setattr(hooks, "chapter_problems", lambda sc: ["chapter 0 weak"]
                        if isinstance(sc, dict) and sc.get("chapters") else [])
    out = research.write_script(story, arts)      # ships the first, valid script instead of raising
    assert out["chapters"][0]["narration"].startswith("So,")
