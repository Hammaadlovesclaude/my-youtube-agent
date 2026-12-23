import json
from datetime import datetime, timezone

from agent.explainer import history

NOW = datetime(2026, 12, 19, 0, 30, tzinfo=timezone.utc)
META = {"date": "2026-12-19", "topic": "How a gaming chip company ended up running AI", "wiki_title": "Nvidia",
        "title": "How Nvidia Ended Up Running the AI World", "duration_seconds": 440.2, "photos": 8,
        "blender_beats": 8, "sources": [{"title": "Nvidia", "url": "u"}],
        "timings": {"voice": 600.0, "render": 900.0}}


def test_record_upload_writes_history_and_record(tmp_path):
    h, r = tmp_path / "h.json", tmp_path / "rec"
    row = history.record_upload(META, "abc123", str(h), str(r), NOW)
    assert row["video_id"] == "abc123" and row["format"] == "explainer"
    rec = json.loads((r / "abc123.json").read_text())
    assert rec["format"] == "explainer" and rec["duration_seconds"] == 440.2 and rec["uploaded_at"].startswith("2026-12-19")
    assert rec["timings"] == META["timings"]
    assert json.loads(h.read_text())[0]["topic"] == META["topic"]


def test_record_upload_is_idempotent_per_day(tmp_path):
    h, r = tmp_path / "h.json", tmp_path / "rec"
    history.record_upload(META, "first", str(h), str(r), NOW)
    again = history.record_upload(META, "second", str(h), str(r), NOW)
    assert again["video_id"] == "first"
    assert len(json.loads(h.read_text())) == 1 and not (r / "second.json").exists()


def test_uploaded_today_check(tmp_path):
    rows = [{"date": "2026-12-18", "video_id": "x"}, {"date": "2026-12-19", "video_id": ""}]
    assert history.uploaded(rows, "2026-12-19") is None
    assert history.uploaded(rows + [{"date": "2026-12-19", "video_id": "y"}], "2026-12-19")["video_id"] == "y"


def test_covered_topics_include_queued_scripts(tmp_path):
    (tmp_path / "2026-12-20.json").write_text(json.dumps({"topic": "Why the iPod won", "wiki_title": "IPod"}))
    done = history.covered([{"topic": "How Nvidia won", "wiki_title": "Nvidia"}], str(tmp_path))
    assert {d["wiki_title"] for d in done} == {"Nvidia", "IPod"}


def test_repeat_detection():
    done = [{"topic": "How Nvidia ended up running the AI world", "wiki_title": "Nvidia"}]
    assert history.is_repeat("Anything", "Nvidia", done)                                    # same article
    assert history.is_repeat("How Nvidia Ended Up Running the AI World!", "GPU", done)      # same words
    assert not history.is_repeat("How the iPhone killed the BlackBerry", "IPhone", done)


def test_upload_ids_cover_the_weekly_orphan_check(tmp_path):
    (tmp_path / "vid1.json").write_text("{}")
    assert history.upload_ids(str(tmp_path)) == {"vid1"}


def test_check_cli_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(history, "HISTORY_PATH", str(tmp_path / "h.json"))
    assert history.main(["check", "--date", "2026-12-19"]) == 1
    history.record_upload(META, "abc", str(tmp_path / "h.json"), str(tmp_path / "r"), NOW)
    assert history.main(["check", "--date", "2026-12-19"]) == 0


def test_a_run_without_a_date_writes_todays_missing_script_first(tmp_path):
    from datetime import datetime, timezone

    def at(hour):
        return history.next_date(datetime(2026, 12, 24, hour, 41, tzinfo=timezone.utc), str(tmp_path))
    assert at(11) == "2026-12-24"                       # the afternoon attempt can still use it
    assert at(15) == at(21) == "2026-12-25"             # too late for today; 21:41 UTC is the 25th in India already
    (tmp_path / "2026-12-24.json").write_text("{}")
    assert at(11) == "2026-12-25"
