from datetime import datetime, timezone

from scripts.longform_slot import decide


def at(h, m=0):
    return datetime(2026, 12, 16, h, m, tzinfo=timezone.utc)


def vid(date="2026-12-16"):
    return {"date": date, "video_id": "x"}


def test_first_slot_makes_the_one_long_video_with_one_clip_and_two_standalone():
    assert decide([], at(11, 45)) == (True, True, 1, 2)


def test_backup_trigger_skips_filled_first_slot():
    assert decide([vid()], at(12, 30)) == (False, False, 0, 0)


def test_second_slot_makes_only_standalone_shorts_so_the_day_keeps_five():
    # slot 1 made 1 clip (not in the shorts history) + 2 standalone; slot 2 adds 2 more standalone
    assert decide([vid()], at(15, 45), [vid(), vid()]) == (True, False, 0, 2)


def test_second_slot_done_when_four_standalone_shorts_are_up():
    assert decide([vid()], at(15, 45), [vid()] * 4) == (False, False, 0, 0)
    assert decide([vid()], at(22), [vid()] * 5) == (False, False, 0, 0)


def test_second_slot_retry_tops_up_only_what_is_missing():
    assert decide([vid()], at(16), [vid()] * 3) == (True, False, 0, 1)


def test_second_slot_waits_for_its_hour():
    assert decide([vid()], at(14, 59), []) == (False, False, 0, 0)


def test_missed_first_slot_is_made_up_later_with_the_long_video_again():
    assert decide([], at(15, 45)) == (True, True, 1, 2)


def test_a_second_long_video_is_never_made():
    for hour in (11, 15, 20):
        for shorts in ([], [vid()] * 2, [vid()] * 4):
            assert decide([vid()], at(hour), shorts)[1] is False


def test_yesterday_does_not_count():
    assert decide([vid("2026-12-15")], at(11, 45), [vid("2026-12-15")] * 4) == (True, True, 1, 2)


def test_early_trigger_still_makes_the_first_video():
    assert decide([], at(3)) == (True, True, 1, 2)
