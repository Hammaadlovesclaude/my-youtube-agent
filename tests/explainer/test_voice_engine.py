import numpy as np
import pytest

from agent.explainer.render import voice


CHAPTERS = [{"beats": [{"say": "Nvidia was founded in 1993."}, {"say": "It sold 40% more, or $5 trillion."}]},
            {"beats": [{"say": "Then AI arrived."}]}]


def test_qwen_cache_names_depend_on_text_and_voice_settings(monkeypatch):
    a = voice.qwen_cache_name(0, 0, "Hello there.")
    assert a == voice.qwen_cache_name(0, 0, "Hello there.") and a.startswith("q_0_0_")
    assert a != voice.qwen_cache_name(0, 0, "Hello there!")
    monkeypatch.setattr(voice, "QWEN_SPEAKER", "Ryan")
    assert a != voice.qwen_cache_name(0, 0, "Hello there.")
    assert not voice.cache_name(0, 0, "Hello there.").startswith("q_")


def test_qwen_text_only_fixes_symbols_and_says_money_in_the_right_order():
    assert voice.qwen_text("It sold 40% more, or $5 trillion & $1,200 in 1993.") == \
        "It sold 40 percent more, or 5 trillion dollars  and  1,200 dollars in 1993."
    assert voice.qwen_text("Worth $4.2 Billion.") == "Worth 4.2 Billion dollars."


def test_kokoro_says_money_in_the_right_order_too():
    assert "5 trillion dollars" in voice.speakable("Worth $5 trillion.")


def test_level_match_pulls_beats_towards_one_level_within_limits():
    quiet, loud = np.full(24000, 0.01, np.float32), np.full(24000, 0.6, np.float32)
    q, l = voice.level_match(quiet), voice.level_match(loud)
    assert 1.9 < q[0] / quiet[0] < 2.1          # +6 dB cap
    assert l[0] < loud[0] and np.abs(l).max() <= 0.98


def test_resample_changes_length_not_pitch_material():
    x = np.sin(np.linspace(0, 100, 48000)).astype(np.float32)
    assert len(voice.resample(x, 48000)) == 24000 and voice.resample(x, 24000) is x


def test_qwen_failure_falls_back_to_kokoro_for_every_beat(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EXPLAINER_VOICE", "qwen")
    monkeypatch.setattr(voice, "_synth_qwen", lambda c, d: (_ for _ in ()).throw(RuntimeError("no MPS")))
    called = []
    monkeypatch.setattr(voice, "_synth_kokoro", lambda c, d: called.append(1) or "KOKORO")
    assert voice.synth_beats(CHAPTERS, tmp_path) == "KOKORO"
    assert voice.ENGINE == "kokoro" and called
    assert "narrating with Kokoro instead" in capsys.readouterr().out


def test_qwen_success_is_the_one_voice(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPLAINER_VOICE", "qwen")
    monkeypatch.setattr(voice, "_synth_qwen", lambda c, d: "QWEN")
    monkeypatch.setattr(voice, "_synth_kokoro", lambda c, d: pytest.fail("must not mix voices"))
    assert voice.synth_beats(CHAPTERS, tmp_path) == "QWEN" and voice.ENGINE == "qwen"


def test_a_worker_that_leaves_beats_unvoiced_counts_as_a_failure(tmp_path, monkeypatch):
    class Done:
        returncode = 0
    monkeypatch.setattr(voice.subprocess, "run", lambda *a, **k: Done())
    with pytest.raises(RuntimeError, match="unvoiced"):
        voice._synth_qwen(CHAPTERS, tmp_path)
    jobs = __import__("json").loads((tmp_path / "qwen_jobs.json").read_text())
    assert jobs["speaker"] == "Aiden" and jobs["model"].endswith("1.7B-CustomVoice") and len(jobs["items"]) == 3
    assert "casually explaining" in jobs["instruct"]


def test_cached_beats_are_not_synthesised_again(tmp_path, monkeypatch):
    for ci, ch in enumerate(CHAPTERS):
        for bi, b in enumerate(ch["beats"]):
            voice.write_wav(tmp_path / voice.qwen_cache_name(ci, bi, b["say"]), np.zeros(2400, np.float32))
    monkeypatch.setattr(voice.subprocess, "run", lambda *a, **k: pytest.fail("worker must not run"))
    paths = voice._synth_qwen(CHAPTERS, tmp_path)
    assert len(paths) == 2 and len(paths[0]) == 2


def test_worker_detects_broken_half_precision_output():
    from agent.explainer.render import qwen_worker as w
    ok = (np.random.RandomState(0).randn(24000 * 3) * 0.1).astype(np.float32)
    assert w.broken(ok, "three words here") is None
    assert w.broken(np.zeros(24000, np.float32), "x y z") == "silent audio"
    assert w.broken(np.full(100, np.nan, np.float32), "x") == "empty or NaN audio"
    assert "too short" in w.broken(ok[:2400], "a long sentence with many many words in it")


def test_cached_mode_never_runs_the_worker_and_a_gap_falls_back_to_kokoro(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPLAINER_VOICE", "cached")
    monkeypatch.setattr(voice.subprocess, "run", lambda *a, **k: pytest.fail("the Air must never synthesise"))
    with pytest.raises(RuntimeError, match="not synthesising on this machine"):
        voice._synth_qwen(CHAPTERS, tmp_path)
    called = []
    monkeypatch.setattr(voice, "_synth_kokoro", lambda c, d: called.append(1) or "KOKORO")
    assert voice.synth_beats(CHAPTERS, tmp_path) == "KOKORO" and voice.ENGINE == "kokoro" and called


def test_cached_mode_uses_the_runners_files(tmp_path, monkeypatch):
    for ci, ch in enumerate(CHAPTERS):
        for bi, b in enumerate(ch["beats"]):
            voice.write_wav(tmp_path / voice.qwen_cache_name(ci, bi, b["say"]), np.zeros(2400, np.float32))
    monkeypatch.setenv("EXPLAINER_VOICE", "cached")
    monkeypatch.setattr(voice.subprocess, "run", lambda *a, **k: pytest.fail("no worker"))
    monkeypatch.setattr(voice, "_synth_kokoro", lambda c, d: pytest.fail("no mixing"))
    paths = voice.synth_beats(CHAPTERS, tmp_path)
    assert voice.ENGINE == "qwen" and [len(r) for r in paths] == [2, 1]
