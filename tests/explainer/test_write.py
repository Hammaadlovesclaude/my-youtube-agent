import copy
import json

import pytest

from agent.explainer import budget as budgetmod, history, photos, research, schema, write


class ScriptedBudget:
    """Stands in for budget.Budget: answers each labelled call from a list."""

    def __init__(self, answers):
        self.answers, self.log, self.spent = answers, [], 0

    def generate(self, label, prompt, **kw):
        self.log.append((label, 1))
        self.spent += 1
        if not self.answers[label]:
            raise AssertionError(f"unexpected extra {label} call")
        return self.answers[label].pop(0)


SOURCES = [{"title": "Nvidia", "url": "https://en.wikipedia.org/wiki/Nvidia", "text": "x" * 6000},
           {"title": "CUDA", "url": "https://en.wikipedia.org/wiki/CUDA", "text": "y" * 4000}]


@pytest.fixture
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(history, "HISTORY_PATH", str(tmp_path / "h.json"))
    monkeypatch.setattr(history, "EDL_DIR", str(tmp_path / "edl"))
    monkeypatch.setattr(research, "gather", lambda title, related: SOURCES)
    monkeypatch.setattr(photos, "resolve", lambda e, b, w: [])
    monkeypatch.setattr(write, "WORKDIR", str(tmp_path / "work"))


def draft(edl):
    """What the model returns: no sources/topic fields, no resolved photos."""
    d = copy.deepcopy(edl)
    for k in ("date", "sources", "warnings", "photo_log", "factcheck_log"):
        d.pop(k, None)
    return d


def topics(n=1):
    return {"candidates": [{"topic": "How a gaming chip company ended up running the AI world", "wiki_title": "Nvidia",
                            "related_wiki_titles": ["CUDA"], "angle": "a gamble"}][:n]}


def test_happy_path_makes_three_model_calls(offline, edl):
    b = ScriptedBudget({"topic": [topics()], "write": [draft(edl)], "factcheck": [{"issues": []}], "repair": [], "vision": []})
    out = write.write("2026-12-19", b)
    assert [c for c, _ in b.log] == ["topic", "write", "factcheck"]
    assert schema.validate(out)[0] == [] and out["wiki_title"] == "Nvidia"
    assert [s["title"] for s in out["sources"]] == ["Nvidia", "CUDA"]
    assert len(b.log) <= sum(budgetmod.PLAN.values())


def test_factcheck_rewrites_and_drops_are_applied_and_logged(offline, edl):
    flat = schema.beats(edl)
    victim = flat[10]["say"]
    issues = {"issues": [{"i": 10, "verdict": "rewrite", "say": "Nvidia was founded in April 1993.", "reason": "date"},
                         {"i": 41, "verdict": "drop", "reason": "unsupported"}]}
    b = ScriptedBudget({"topic": [topics()], "write": [draft(edl)], "factcheck": [issues], "repair": [], "vision": []})
    out = write.write("2026-12-19", b)
    flat2 = schema.beats(out)
    assert flat2[10]["say"] == "Nvidia was founded in April 1993."
    assert len(flat2) == len(flat) - 1
    assert any("rewritten" in line and victim in line for line in out["factcheck_log"])
    assert any("dropped" in line for line in out["factcheck_log"])


def test_a_drop_that_breaks_the_rules_triggers_one_repair(offline, edl):
    flat = schema.beats(edl)
    drop_ids = [i for i, b in enumerate(flat) if b["visual"]["type"] == "photo"][:4]      # leaves 4 photo beats
    issues = {"issues": [{"i": i, "verdict": "drop", "reason": "x"} for i in drop_ids[:4]]}
    # the repair returns a script with five photo beats again
    fixed = draft(edl)
    b = ScriptedBudget({"topic": [topics()], "write": [draft(edl)], "factcheck": [issues], "repair": [fixed], "vision": []})
    write.write("2026-12-19", b)
    assert [c for c, _ in b.log] == ["topic", "write", "factcheck", "repair"]


def test_an_invalid_first_draft_is_repaired(offline, edl):
    bad = draft(edl)
    for beat in schema.beats(bad):
        beat["say"] = "Short."
    b = ScriptedBudget({"topic": [topics()], "write": [bad], "factcheck": [{"issues": []}], "repair": [draft(edl)], "vision": []})
    out = write.write("2026-12-19", b)
    assert [c for c, _ in b.log] == ["topic", "write", "repair", "factcheck"]
    assert any("validation" in line for line in out["factcheck_log"])


def test_it_gives_up_after_two_repairs_and_says_why(offline, edl):
    bad = draft(edl)
    for beat in schema.beats(bad):
        beat["say"] = "Short."
    b = ScriptedBudget({"topic": [topics()], "write": [bad], "factcheck": [], "vision": [],
                        "repair": [copy.deepcopy(bad), copy.deepcopy(bad)]})
    with pytest.raises(ValueError, match="words in the narration"):
        write.write("2026-12-19", b)
    assert [c for c, _ in b.log].count("repair") == write.MAX_REPAIRS


def test_topic_pick_skips_repeats_and_missing_articles(offline, monkeypatch, tmp_path):
    (tmp_path / "h.json").write_text(json.dumps([{"date": "2026-12-01", "video_id": "v", "topic": "How Nvidia won",
                                                  "wiki_title": "Nvidia"}]))
    cands = {"candidates": [
        {"topic": "Nvidia again", "wiki_title": "Nvidia", "related_wiki_titles": []},
        {"topic": "A ghost", "wiki_title": "No such page", "related_wiki_titles": []},
        {"topic": "How Intel lost mobile", "wiki_title": "Intel", "related_wiki_titles": ["Atom"]}]}

    def gather(title, related):
        if title == "No such page":
            raise RuntimeError("no article")
        return [{"title": title, "url": "u", "text": "z" * 12000}]
    monkeypatch.setattr(research, "gather", gather)
    got = write.pick_topic(ScriptedBudget({"topic": [cands]}), "2026-12-19")
    assert got["wiki_title"] == "Intel"


def test_budget_error_stops_the_run(offline):
    class Broke:
        def generate(self, *a, **k):
            raise budgetmod.BudgetError("used up")
    with pytest.raises(budgetmod.BudgetError):
        write.write("2026-12-19", Broke())


def test_save_is_atomic_and_main_skips_an_existing_day(tmp_path, capsys):
    path = write.save({"a": 1}, "2026-12-19", str(tmp_path))
    assert json.load(open(path)) == {"a": 1} and not list(tmp_path.glob("*.tmp"))
    assert write.main(["--date", "2026-12-19", "--out-dir", str(tmp_path)]) == 0
    assert "already exists" in capsys.readouterr().out


def test_the_repair_prompt_carries_the_source_text(offline, edl):
    prompts = []

    class Spy(ScriptedBudget):
        def generate(self, label, prompt, **kw):
            prompts.append((label, prompt))
            return super().generate(label, prompt, **kw)
    bad = draft(edl)
    for beat in schema.beats(bad):
        beat["say"] = "Short."
    b = Spy({"topic": [topics()], "write": [bad], "factcheck": [{"issues": []}], "repair": [draft(edl)], "vision": []})
    write.write("2026-12-19", b)
    repair = next(p for label, p in prompts if label == "repair")
    assert "x" * 100 in repair and "=== SOURCE: Wikipedia article \"Nvidia\"" in repair
