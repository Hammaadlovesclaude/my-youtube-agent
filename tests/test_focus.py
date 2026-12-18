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


def test_one_long_video_a_day_is_nvidia_ai_the_other_a_product():
    day = ON.isoformat()
    assert focus.longform_wants_focus([], ON)
    nvidia = [{"date": day, "video_id": "a", "product": "Nvidia Shield 2", "title": "Shield 2 is back"}]
    phone = [{"date": day, "video_id": "b", "product": "iPhone Duo", "title": "iPhone Duo review"}]
    assert not focus.longform_wants_focus(nvidia, ON)
    assert focus.longform_wants_focus(phone, ON)
    assert not focus.longform_wants_focus([], OFF)
    assert "PRODUCT" in focus.pick_note(False, ON) and "Nvidia" in focus.pick_note(True, ON)
    assert focus.pick_note(True, OFF) == "" and focus.shorts_note(OFF) == ""
    assert "half" in focus.shorts_note(ON)
