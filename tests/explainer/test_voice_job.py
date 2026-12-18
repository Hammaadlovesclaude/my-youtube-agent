import json

import numpy as np

from agent.explainer import schema, voice_job
from agent.explainer.render import voice


def fake_synth(monkeypatch, engine="qwen"):
    namer = voice.qwen_cache_name if engine == "qwen" else voice.cache_name

    def synth(chapters, out):
        voice.ENGINE = engine
        rows = []
        for ci, ch in enumerate(chapters):
            row = []
            for bi, b in enumerate(ch["beats"]):
                p = __import__("pathlib").Path(out) / namer(ci, bi, b["say"])
                voice.write_wav(p, np.full(4800 + 240 * bi, 0.1, np.float32))
                row.append(p)
            rows.append(row)
        open(__import__("os").path.join(out, "qwen_jobs.json"), "w").write("{}")
        return rows
    monkeypatch.setattr(voice, "synth_beats", synth)


def test_manifest_lists_every_beat_with_the_renderers_cache_name(edl, tmp_path, monkeypatch):
    fake_synth(monkeypatch)
    m = voice_job.run(edl, str(tmp_path))
    n = sum(len(c["beats"]) for c in edl["chapters"])
    assert m["engine"] == "qwen" and len(m["beats"]) == n and m["model"].endswith("CustomVoice")
    first = edl["chapters"][0]["beats"][0]["say"]
    assert m["beats"][0]["file"] == voice.qwen_cache_name(0, 0, first)
    assert json.load(open(tmp_path / "manifest.json"))["speech_seconds"] == m["speech_seconds"] > 0
    assert not (tmp_path / "qwen_jobs.json").exists()                # job file is not part of the delivery


def test_the_air_accepts_a_complete_folder_and_rejects_gaps_and_stale_scripts(edl, tmp_path, monkeypatch):
    fake_synth(monkeypatch, "kokoro")
    m = voice_job.run(edl, str(tmp_path))
    assert m["engine"] == "kokoro" and voice_job.check(m, edl, str(tmp_path)) == []
    (tmp_path / m["beats"][3]["file"]).unlink()
    assert voice_job.check(m, edl, str(tmp_path)) == [f"missing {m['beats'][3]['file']}"]
    shorter = json.loads(json.dumps(edl))
    shorter["chapters"][0]["beats"].pop()
    assert any("manifest has" in p for p in voice_job.check(m, shorter, str(tmp_path)))


def test_check_cli_prints_the_engine_or_fails(edl, tmp_path, monkeypatch, capsys):
    fake_synth(monkeypatch)
    out = tmp_path / "voice"
    voice_job.run(edl, str(out))
    edl_path = tmp_path / "e.json"
    edl_path.write_text(json.dumps(edl))
    assert voice_job.main(["--date", "2026-12-19", "--edl", str(edl_path), "--check", str(out)]) == 0
    assert capsys.readouterr().out.strip() == "qwen"
    assert voice_job.main(["--date", "2026-12-19", "--edl", str(edl_path), "--check", str(tmp_path / "empty")]) == 1
    assert "no usable manifest" in capsys.readouterr().err


def test_names_are_stable_across_the_air_normalisation(edl):
    """The runner names files from the committed EDL; the Air renders from the same text, so the names must match."""
    schema.normalize(edl)
    a = [voice.qwen_cache_name(ci, bi, b["say"]) for ci, c in enumerate(edl["chapters"]) for bi, b in enumerate(c["beats"])]
    schema.normalize(edl)
    assert a == [voice.qwen_cache_name(ci, bi, b["say"]) for ci, c in enumerate(edl["chapters"]) for bi, b in enumerate(c["beats"])]
