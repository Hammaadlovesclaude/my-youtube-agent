"""The Nvidia + AI topic focus (agent/longform/focus.py) is on until
2027-01-01 and switches itself off on that day."""
from datetime import date

from agent.longform import focus

ON, OFF = date(2026, 12, 31), date(2027, 1, 1)


def test_on_before_end_off_on_end_date():
    assert focus.active(ON) and not focus.active(OFF)
    assert "Nvidia" in focus.note(ON) and focus.note(OFF) == ""
    assert focus.feeds(ON) and focus.feeds(OFF) == {}


def test_focus_headlines_move_first_only_while_on():
    hs = [{"title": "iPhone 18 Pro leak", "summary": ""},
          {"title": "Nvidia RTX 5090 price cut", "summary": ""},
          {"title": "Pixel 11 render", "summary": ""},
          {"title": "OpenAI ships GPT-6.3", "summary": ""}]
    assert [h["title"] for h in focus.first(hs, ON)][:2] == ["Nvidia RTX 5090 price cut", "OpenAI ships GPT-6.3"]
    assert focus.first(hs, OFF) == hs


def test_ordinary_words_do_not_match():
    assert not focus.matches({"title": "Fujifilm X-T6 review", "summary": "a camera with great AF"})
