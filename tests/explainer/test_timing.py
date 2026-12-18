import csv

from agent.explainer import timing


def test_record_sums_steps_and_appends_csv_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPLAINER_WORK", str(tmp_path / "w"))
    monkeypatch.setenv("EXPLAINER_DATE", "2026-12-19")
    monkeypatch.setenv("EXPLAINER_TIMINGS_CSV", str(tmp_path / "t.csv"))
    timing.record("voice", 1860)
    timing.record("blender_chip_hero_1", 380)
    timing.record("blender_neural_net_1", 420)
    timing.record("render", 840)
    timing.record("voice", 60)                      # a resumed run adds to the step
    assert timing.load(str(tmp_path / "w"))["voice"] == 1920
    rows = list(csv.reader(open(tmp_path / "t.csv")))
    assert rows[0] == ["2026-12-19", "voice", "1860"] and len(rows) == 5


def test_summary_groups_blender_shots_and_orders_by_time():
    s = timing.summary({"voice": 1860, "blender_a_1": 900, "blender_b_1": 780, "render": 840, "package": 30})
    assert s.startswith("TOTAL 1h13m (voice 31m, blender 28m, render 14m, package 30s")


def test_timed_context_manager_and_silence_without_a_work_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("EXPLAINER_WORK", raising=False)
    with timing.timed("x"):
        pass
    assert not list(tmp_path.iterdir())
    monkeypatch.setenv("EXPLAINER_WORK", str(tmp_path))
    monkeypatch.setenv("EXPLAINER_TIMINGS_CSV", str(tmp_path / "t.csv"))
    with timing.timed("x"):
        pass
    assert "x" in timing.load(str(tmp_path))


def test_runner_voice_time_is_shown_but_not_added_to_the_total():
    s = timing.summary({"script-wait": 4000, "info_voice_on_runner": 2400, "render": 600})
    assert s.startswith("TOTAL 1h16m") and s.endswith("; voice on runner 40m (not in total)")
