from datetime import datetime, timezone

from scripts.longform_slot import decide


def at(h, m=0):
    return datetime(2026, 12, 16, h, m, tzinfo=timezone.utc)


def vid(date="2026-12-16"):
    return {"date": date, "video_id": "x"}


def test_first_slot_runs_with_one_clip_and_two_standalone():
    assert decide([], at(11, 45)) == (True, 1, 2)


def test_backup_trigger_skips_filled_first_slot():
    assert decide([vid()], at(12, 30)) == (False, 0, 0)


def test_second_slot_runs_with_one_clip_and_one_standalone():
    assert decide([vid()], at(15, 45)) == (True, 1, 1)


def test_missed_first_slot_is_made_up_later():
    assert decide([], at(15, 45)) == (True, 1, 2)


def test_two_done_means_done_for_the_day():
    assert decide([vid(), vid()], at(22)) == (False, 0, 0)


def test_yesterday_does_not_count():
    assert decide([vid("2026-12-15")] * 2, at(11, 45)) == (True, 1, 2)


def test_early_trigger_still_makes_the_first_video():
    assert decide([], at(3)) == (True, 1, 2)
