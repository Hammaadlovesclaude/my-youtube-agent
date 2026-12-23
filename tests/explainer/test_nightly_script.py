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
    assert "explainer-running" in s and 'rm -f "$LOCK"' in s and "trap cleanup EXIT" in s   # busy marker, removed however it ends
    assert "explainer-failed.yml" in s and "explainer-script.yml" in s and "manual-upload.yml" in s
    assert "history check" in s                                        # never uploads a day twice
    assert "explainer-timings.csv" in open(os.path.join(ROOT, "agent", "explainer", "timing.py")).read()
    assert 'ARGS=("$@")' in s                                          # the caffeinate re-exec keeps the flags


def test_setup_script_installs_a_05_00_launch_agent_with_the_fallback_voice():
    s = open(os.path.join(ROOT, "scripts", "setup_explainer_air.sh")).read()
    assert "<key>Hour</key><integer>5</integer><key>Minute</key><integer>0</integer>" in s
    assert "com.hammaad.explainer-nightly" in s and ".local/bin" in s and "$HOME/bin" in s
    assert "kokoro-v1.0.onnx" in s and "qwen-tts" not in s and "torch" not in s.replace("no torch", "")   # voice is made on the runner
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


def test_air_frees_memory_before_the_heavy_steps_and_reopens_chrome_at_the_end():
    s = open(SCRIPT).read()
    assert "KEEP_APPS='Finder|Fluent|StillOnMac|AlDente|Tailscale'" in s
    assert "lsappinfo" in s and "kill -TERM" in s and 'log "quit: $app"' in s
    assert 'open -a "Google Chrome"' in s and "trap cleanup EXIT" in s
    assert '[ "$LOCAL" = 0 ] && quit_apps' in s and s.index("quit_apps\n") < s.index("run assets")
    assert "ancestors" in s                                              # never quits its own terminal


def test_air_downloads_the_runners_narration_and_never_loads_the_voice_model():
    s = open(SCRIPT).read()
    assert "explainer-voice-$DATE" in s and "EXPLAINER_VOICE=cached" in s and "EXPLAINER_VOICE=kokoro" in s
    assert '"${EXPLAINER_WORKERS:-2}"' in s
    assert "--voice-dir" in s


def test_voice_runs_in_its_own_long_job_that_holds_no_data_lock():
    wf = open(os.path.join(ROOT, ".github", "workflows", "explainer-script.yml")).read()
    top, voice = wf.split("\n  voice:\n")
    assert "timeout-minutes: 150" in voice and "needs: write" in voice and "explainer-voice-${{ needs.write.outputs.date }}" in voice
    assert "QWEN_DEVICE: cpu" in voice and "download.pytorch.org/whl/cpu" in voice and "kokoro-onnx" in voice
    assert "repo-data-writers" in top and "repo-data-writers" not in voice
    assert "\nconcurrency:" not in wf                                    # the lock is on the write job only


def test_the_next_days_script_is_started_by_the_on_time_signal_and_voiced_once():
    wf = open(os.path.join(ROOT, ".github", "workflows", "explainer-script.yml")).read()
    top, voice = wf.split("\n  voice:\n")
    assert "types: [longform-slot]" in top                                # GitHub's own cron ran 6-9 hours late
    assert "date -u -d tomorrow" in top                                   # a late start after 18:30 UTC keeps its day
    assert "explainer-voice-$VIDEO_DATE" in top and "actions: read" in top
    assert "needs.write.outputs.voice == 'true'" in voice
