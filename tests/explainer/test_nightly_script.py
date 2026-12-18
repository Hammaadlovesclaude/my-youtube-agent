import os
import subprocess

from agent import store

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SCRIPT = os.path.join(ROOT, "scripts", "explainer_nightly.sh")


def test_scripts_are_valid_bash():
    for name in ("explainer_nightly.sh", "setup_explainer_air.sh"):
        assert subprocess.run(["bash", "-n", os.path.join(ROOT, "scripts", name)]).returncode == 0


def test_nightly_script_has_the_promised_behaviour():
    s = open(SCRIPT).read()
    assert "caffeinate -i" in s                                         # stays awake while it runs
    assert "explainer-running" in s and "trap 'rm -f \"$LOCK\"' EXIT" in s   # busy marker, removed however it ends
    assert "explainer-failed.yml" in s and "explainer-script.yml" in s and "manual-upload.yml" in s
    assert "history check" in s                                        # never uploads a day twice
    assert "explainer-timings.csv" in open(os.path.join(ROOT, "agent", "explainer", "timing.py")).read()
    assert 'ARGS=("$@")' in s                                          # the caffeinate re-exec keeps the flags


def test_setup_script_installs_a_05_00_launch_agent_with_both_voices():
    s = open(os.path.join(ROOT, "scripts", "setup_explainer_air.sh")).read()
    assert "<key>Hour</key><integer>5</integer><key>Minute</key><integer>0</integer>" in s
    assert "com.hammaad.explainer-nightly" in s and ".local/bin" in s and "$HOME/bin" in s
    assert "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice" in s and "qwen-tts" in s and "kokoro-v1.0.onnx" in s
    assert "python 3.12" in s.lower() or "--python 3.12" in s


def test_local_flag_never_touches_github(tmp_path):
    s = open(SCRIPT).read()
    # every gh / git call sits behind LOCAL = 0
    body = s.split('log "=== explainer')[1]
    assert body.index('if [ "$LOCAL" = 0 ]') < body.index("git pull")
    assert "gh workflow run" not in body.split('if [ "$LOCAL" = 1 ]')[0].split('if [ "$LOCAL" = 0 ]')[0]


def test_explainer_uploads_are_known_to_the_orphan_check(tmp_path, monkeypatch):
    (tmp_path / "abc123.json").write_text("{}")
    monkeypatch.setattr(store, "EXPLAINER_DIR", str(tmp_path))
    assert store.explainer_upload_ids() == {"abc123"}


def test_upload_is_never_dispatched_twice_by_the_script_itself():
    s = open(SCRIPT).read()
    assert "upload-dispatched" in s and s.index("upload-dispatched") < s.index("dispatch_and_wait manual-upload.yml")
    assert "check YouTube" in s


def test_the_record_step_goes_red_when_the_record_cannot_be_pushed():
    s = open(os.path.join(ROOT, ".github", "workflows", "manual-upload.yml")).read()
    record = s.split("- name: Record it")[1]
    assert "for attempt in 1 2 3 4 5" in record and "resolve_data_conflicts.py" in record and record.rstrip().endswith("exit 1")


def test_the_pull_runs_on_every_run_not_behind_a_done_marker():
    s = open(SCRIPT).read()
    assert "run pull" not in s and "git pull --ff-only origin main || fail pull" in s
