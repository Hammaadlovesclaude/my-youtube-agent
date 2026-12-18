import json

import pytest

from agent import llm
from agent.explainer import budget
from agent.longform import usage


def test_planned_gemini_calls_stay_under_15():
    assert sum(budget.PLAN.values()) < 15
    assert budget.PLAN["repair"] <= 2 and budget.PLAN["vision"] <= 4
    assert budget.CAP <= 30


def book(provider, n):
    usage.take(provider, n)


def test_preflight_passes_on_a_fresh_day(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    budget.Budget().preflight()


def test_preflight_fails_early_when_the_normal_videos_would_be_starved(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(budget, "normal_video_done", lambda: False)
    book("gemini_text", usage.CAPS["gemini_text"] - budget.CAP - budget.RESERVE + 1)
    with pytest.raises(budget.BudgetError, match="kept for the normal videos"):
        budget.Budget().preflight()


def test_preflight_fails_when_the_explainer_share_is_spent(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    book("explainer_gemini", usage.CAPS["explainer_gemini"] - 2)
    with pytest.raises(budget.BudgetError, match="used up"):
        budget.Budget().preflight()


def test_preflight_needs_a_key(monkeypatch):
    for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(budget.BudgetError, match="no GEMINI_API_KEY"):
        budget.Budget().preflight()


def fake_models(monkeypatch, fail_first=0):
    """Gemini that answers {"ok": true}, after `fail_first` busy answers per logical call."""
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_API_KEY_2", "k2")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    state = {"n": 0}

    def fake(model, prompt, system, want_json, temperature, timeout, images=None, key=None):
        state["n"] += 1
        if state["n"] <= fail_first:
            raise llm._HTTPFailure(429, "quota")
        return json.dumps({"ok": True})
    monkeypatch.setattr(llm, "_gemini", fake)
    return state


def test_a_normal_call_books_one_entry_in_both_ledgers(monkeypatch):
    fake_models(monkeypatch)
    b = budget.Budget()
    assert b.generate("write", "p", want_json=True) == {"ok": True}
    assert (b.spent, usage.used("explainer_gemini"), usage.used("gemini_text")) == (1, 1, 1)


def test_fallbacks_across_models_are_counted_as_the_attempts_they_are(monkeypatch):
    fake_models(monkeypatch, fail_first=2)
    b = budget.Budget()
    b.generate("write", "p", want_json=True)
    assert b.spent == 3 and usage.used("gemini_text") == 3


def test_the_guard_stops_a_call_that_would_pass_the_budget(monkeypatch):
    state = fake_models(monkeypatch, fail_first=1000)      # every model refuses
    b = budget.Budget(cap=5)
    with pytest.raises(llm.LLMError):
        b.generate("write", "p", want_json=True)
    assert state["n"] == 5 and b.spent == 5                # six models/keys were available; it stopped at the cap
    assert usage.used("gemini_text") == 5 and usage.used("explainer_gemini") == 5
    with pytest.raises(budget.BudgetError, match="used up before 'factcheck'"):
        b.generate("factcheck", "p")
    assert state["n"] == 5


def test_a_second_run_the_same_day_gets_only_what_is_left(monkeypatch):
    fake_models(monkeypatch)
    for _ in range(6):
        budget.Budget().generate("x", "p", want_json=True)
    assert budget.Budget().cap == usage.CAPS["explainer_gemini"] - 6


def test_no_reserve_once_the_days_normal_long_form_is_up(monkeypatch, tmp_path):
    """The Air starts at 05:00 IST = 23:30 UTC, after both normal slots of that UTC day: a heavy day must not block it."""
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    book("gemini_text", usage.CAPS["gemini_text"] - budget.CAP - 5)        # only 5 more than the explainer's own cap
    monkeypatch.setattr(budget, "normal_video_done", lambda: False)
    with pytest.raises(budget.BudgetError):
        budget.Budget().preflight()
    monkeypatch.setattr(budget, "normal_video_done", lambda: True)
    budget.Budget().preflight()


def test_normal_video_done_reads_todays_utc_row(monkeypatch, tmp_path):
    path = tmp_path / "h.json"
    path.write_text(json.dumps([{"date": "2026-12-17", "video_id": "a"}, {"date": "2026-12-18", "video_id": ""}]))
    monkeypatch.setattr(budget, "LONGFORM_HISTORY", str(path))
    assert budget.normal_video_done("2026-12-17") and not budget.normal_video_done("2026-12-18")
    assert not budget.normal_video_done("2026-12-19")
    monkeypatch.setattr(budget, "LONGFORM_HISTORY", str(tmp_path / "missing.json"))
    assert not budget.normal_video_done("2026-12-17")
