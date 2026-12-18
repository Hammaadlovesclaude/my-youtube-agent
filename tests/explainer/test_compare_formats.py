import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from scripts import compare_formats as cf  # noqa: E402

TODAY = date(2026, 12, 20)


def days(upload, views, minutes_per_view=2.0):
    start = date.fromisoformat(upload)
    return [{"day": str(date.fromordinal(start.toordinal() + i)), "views": v, "minutes": v * minutes_per_view,
             "avg_duration": minutes_per_view * 60} for i, v in enumerate(views)]


def write(root, fmt, vid, day, duration, title="t"):
    if fmt == "long-form":
        p = root / "data" / "longform" / day[:7] / f"{vid}.json"
        body = {"video_id": vid, "rendered_at": f"{day}T12:00:00+00:00", "duration_seconds": duration, "title": title}
    else:
        p = root / "data" / "explainer" / f"{vid}.json"
        body = {"video_id": vid, "uploaded_at": f"{day}T00:30:00+00:00", "duration_seconds": duration, "title": title}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(body))


def test_load_videos_reads_both_formats(tmp_path):
    write(tmp_path, "long-form", "L1", "2026-12-10", 350)
    write(tmp_path, "explainer", "E1", "2026-12-11", 440)
    got = cf.load_videos(str(tmp_path))
    assert [(v["format"], v["video_id"]) for v in got] == [("long-form", "L1"), ("explainer", "E1")]


def test_window_views_only_counts_complete_windows():
    d = days("2026-12-18", [10, 20, 30])
    assert cf.window_views(d, "2026-12-18", 1, TODAY) == 10
    assert cf.window_views(d, "2026-12-18", 3, TODAY) is None     # only 2 days old: the 3-day window is not complete
    assert cf.window_views(days("2026-12-10", [5, 5, 5, 5, 5, 5, 5, 5]), "2026-12-10", 7, TODAY) == 35


def test_summary_medians_and_average_view_duration():
    videos = [{"format": "long-form", "video_id": f"L{i}", "date": "2026-12-01", "duration": 300} for i in range(3)] + \
             [{"format": "explainer", "video_id": f"E{i}", "date": "2026-12-01", "duration": 450} for i in range(2)]
    stats = {f"L{i}": {"days": days("2026-12-01", [100 * (i + 1)] + [10] * 8, 1.0)} for i in range(3)}
    stats.update({f"E{i}": {"days": days("2026-12-01", [50 + 200 * i] + [20] * 8, 3.0)} for i in range(2)})
    s = cf.summarize(videos, stats, TODAY)
    assert s["long-form"]["count"] == 3 and s["explainer"]["count"] == 2
    assert s["long-form"]["windows"][1] == 200 and s["long-form"]["windows"][3] == 220     # medians of 100/200/300 (+20)
    assert s["explainer"]["windows"][7] == (50 + 120 + 250 + 120) / 2
    assert round(s["long-form"]["avg_duration"]) == 60 and round(s["explainer"]["avg_duration"]) == 180
    assert round(s["explainer"]["pct_of_length"], 2) == 0.4


def test_videos_without_stats_are_counted_but_not_measured():
    videos = [{"format": "explainer", "video_id": "E", "date": "2026-12-19", "duration": 400}]
    s = cf.summarize(videos, {}, TODAY)
    assert s["explainer"]["count"] == 1 and s["explainer"]["measured"] == 0 and s["explainer"]["windows"][7] is None
    assert "n/a" in cf.render(s)


def test_render_prints_a_row_per_format():
    s = cf.summarize([{"format": "long-form", "video_id": "L", "date": "2026-12-01", "duration": 300}],
                     {"L": {"days": days("2026-12-01", [10] * 8)}}, TODAY)
    text = cf.render(s)
    assert "long-form" in text and "1st day" in text and "avg view (s)" in text
    assert "no long-form or explainer" in cf.render({})


def test_refresh_fetches_only_what_is_not_final(tmp_path):
    videos = [{"format": "explainer", "video_id": "new", "date": "2026-12-19", "duration": 400},
              {"format": "explainer", "video_id": "old", "date": "2026-11-01", "duration": 400}]
    stats = {"old": {"days": days("2026-11-01", [1] * 8), "age_days": 40}}
    asked = []

    def fetch(vid, start, end):
        asked.append(vid)
        return {"available": True, "days": days(start, [7, 8])}
    assert cf.refresh(videos, stats, TODAY, fetch) == 1
    assert asked == ["new"] and stats["new"]["days"][0]["views"] == 7


def test_refresh_survives_an_unavailable_api(capsys):
    videos = [{"format": "explainer", "video_id": "x", "date": "2026-12-19", "duration": 400}]
    assert cf.refresh(videos, {}, TODAY, lambda *a: {"available": False, "reason": "no scope"}) == 0
    assert "no scope" in capsys.readouterr().out
