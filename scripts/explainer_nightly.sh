#!/bin/bash
# The nightly explainer video, run on the MacBook Air by the LaunchAgent (scripts/setup_explainer_air.sh).
#
#   explainer_nightly.sh                      the real run: pull, write the script on GitHub, render, upload
#   explainer_nightly.sh --local --edl F.json render only: no git, no GitHub, no upload (tests on any Mac)
#   options: --draft (960x540 and 16-sample 3D), --date YYYY-MM-DD, --workdir DIR, --force-voice kokoro,
#            --voice-dir DIR (with --local: narration WAVs + manifest.json from agent.explainer.voice_job)
#
# The narration is made on GitHub (explainer-script.yml, voice job) because the 8 GB Air cannot hold the 1.7B
# voice model; this job downloads it. A real run also quits the foreground apps for memory and reopens Chrome at the end.
#
# Idempotent: every finished step leaves a marker in <workdir>/.done, so a re-run the same day resumes, and
# nothing is uploaded when content/explainer_history.json already has the day. A failure dispatches
# explainer-failed.yml (a red run on GitHub) and stops.
set -uo pipefail

ARGS=("$@")
LOCAL=0; DRAFT=0; EDL_ARG=""; DATE_ARG=""; WORKDIR_ARG=""; VOICE_SRC=""
while [ $# -gt 0 ]; do
  case "$1" in
    --local) LOCAL=1 ;;
    --draft) DRAFT=1 ;;
    --edl) EDL_ARG="$2"; shift ;;
    --date) DATE_ARG="$2"; shift ;;
    --workdir) WORKDIR_ARG="$2"; shift ;;
    --force-voice) export EXPLAINER_VOICE="$2"; shift ;;
    --voice-dir) VOICE_SRC="$2"; shift ;;    # --local: use narration a runner (or voice_job.py) already made
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
  shift
done

# Keep the Air awake for the whole job.
if [ -z "${EXPLAINER_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  export EXPLAINER_CAFFEINATED=1
  exec caffeinate -i "$0" ${ARGS[@]+"${ARGS[@]}"}
fi

REPO="${EXPLAINER_REPO:-$HOME/Developer/my-youtube-agent}"
PY="${EXPLAINER_PY:-$REPO/.venv-explainer/bin/python}"
DATE="${DATE_ARG:-$(date +%F)}"
WORK="${WORKDIR_ARG:-$REPO/workdir/explainer/$DATE}"
LOG="${EXPLAINER_LOG:-$HOME/Library/Logs/explainer-nightly.log}"
LOCK="${EXPLAINER_LOCK:-$HOME/explainer-running}"
EDL="$REPO/content/explainer/$DATE.json"
[ -n "$EDL_ARG" ] && EDL="$EDL_ARG"
OUT="$WORK/out"
export EXPLAINER_WORK="$WORK" EXPLAINER_DATE="$DATE" QWEN_BATCH="${QWEN_BATCH:-1}"
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
[ -x "$HOME/bin/ffmpeg" ] && export FFMPEG_BIN="${FFMPEG_BIN:-$HOME/bin/ffmpeg}" FFPROBE_BIN="${FFPROBE_BIN:-$HOME/bin/ffprobe}"
[ -x "$HOME/Applications/Blender.app/Contents/MacOS/Blender" ] && export BLENDER_BIN="${BLENDER_BIN:-$HOME/Applications/Blender.app/Contents/MacOS/Blender}"
export QWEN_PYTHON="${QWEN_PYTHON:-$PY}"
export PATH="$HOME/bin:$HOME/.local/bin:$PATH"

mkdir -p "$(dirname "$LOG")" "$WORK/.done"
exec >>"$LOG" 2>&1
cd "$REPO" || exit 1

log() { echo "[$(date '+%F %T')] $*"; }
STEP="start"

# A lock file so other sessions can see the Air is busy; removed however the job ends.
if [ -f "$LOCK" ] && kill -0 "$(sed -n 's/^pid //p' "$LOCK" 2>/dev/null)" 2>/dev/null; then
  log "another explainer job is running (pid in $LOCK); leaving it alone"
  exit 0
fi
START_ISO="$(date '+%F %T')"
lock() { STEP="$1"; printf 'pid %s\nstarted %s\nstep %s\nupdated %s\n' "$$" "$START_ISO" "$STEP" "$(date '+%F %T')" > "$LOCK"; }
QUIT_DONE=0
cleanup() {
  rm -f "$LOCK"
  [ "$QUIT_DONE" = 1 ] && open -a "Google Chrome" >/dev/null 2>&1   # WhatsApp Web and Pilot need it later
}
trap cleanup EXIT
JOB_T0=$SECONDS

# Frees memory on the 8 GB Air (same method as ~/bin/air-heavy quit_apps): quits every foreground app except these.
KEEP_APPS='Finder|Fluent|StillOnMac|AlDente|Tailscale'
quit_apps() {
  QUIT_DONE=1
  local ancestors=" " p=$$
  while [ -n "$p" ] && [ "$p" -gt 1 ] 2>/dev/null; do ancestors="$ancestors$p "; p="$(ps -o ppid= -p "$p" | tr -d ' ')"; done
  while read -r app; do
    [[ -z "$app" || "$app" =~ ^($KEEP_APPS)$ ]] && continue
    pid="$(lsappinfo info -only pid "$app" | grep -o '[0-9]*' | head -1)"
    [ -z "$pid" ] && continue
    case "$ancestors" in *" $pid "*) continue ;; esac     # never quit the terminal this job runs in
    kill -TERM "$pid" 2>/dev/null && log "quit: $app"
  done < <(lsappinfo list | awk -F'"' '/^ *[0-9]+\) "/{name=$2} /type="Foreground"/{print name}')
  sleep 10
}

fail() {   # fail <step> <reason>
  log "FAILED at $1: $2"
  if [ "$LOCAL" = 0 ]; then
    gh workflow run explainer-failed.yml --ref main -f step="$1" -f reason="$(echo "$2" | cut -c1-200)" -f date="$DATE" \
      || log "could not dispatch explainer-failed.yml"
  fi
  "$PY" -m agent.explainer.timing summary | sed "s/^/[timings so far] /"
  exit 1
}

# run <step> <timing-name> <command...>: skips a finished step, times it, fails the job if it fails.
run() {
  local step="$1" tname="$2"; shift 2
  if [ -f "$WORK/.done/$step" ]; then log "$step: already done"; return 0; fi
  lock "$step"; log "$step: start"
  local t0=$SECONDS
  if ! "$@"; then fail "$step" "command failed: $*"; fi
  [ "$tname" != "-" ] && "$PY" -m agent.explainer.timing record --step "$tname" --seconds $((SECONDS - t0))
  touch "$WORK/.done/$step"; log "$step: done in $((SECONDS - t0))s"
}

# dispatch <workflow> <grep-token> [gh workflow run args...]: starts a workflow and waits for its run to succeed.
dispatch_and_wait() {
  local wf="$1" token="$2"; shift 2
  local since; since="$(date -u +%FT%TZ)"
  gh workflow run "$wf" --ref main "$@" || return 1
  local id=""
  for _ in $(seq 1 18); do
    sleep 10
    id="$(gh run list --workflow "$wf" --limit 15 --json databaseId,displayTitle,createdAt \
        --jq "[.[] | select(.displayTitle | contains(\"$token\")) | select(.createdAt >= \"$since\")] | .[0].databaseId // empty")"
    [ -n "$id" ] && break
  done
  [ -z "$id" ] && { log "could not find the $wf run"; return 1; }
  log "$wf run $id: waiting"
  gh run watch "$id" --interval 30 --exit-status >/dev/null || { log "$wf run $id failed: $(gh run view "$id" --json url -q .url)"; return 1; }
}

log "=== explainer $DATE (local=$LOCAL draft=$DRAFT) ==="

if [ "$LOCAL" = 0 ]; then
  # Every run, not once: the history check below must see what the upload workflow has pushed.
  t0=$SECONDS; lock pull; log "pull: start"
  git pull --ff-only origin main || fail pull "git pull failed"
  "$PY" -m agent.explainer.timing record --step git-pull --seconds $((SECONDS - t0))
  if "$PY" -m agent.explainer.history check --date "$DATE" >/dev/null; then
    log "today's explainer is already uploaded; nothing to do"; exit 0
  fi
  write_script() {
    [ -f "$EDL" ] && { log "script for $DATE already in the repo"; return 0; }
    local token="$DATE-$RANDOM"
    dispatch_and_wait explainer-script.yml "$token" -f date="$DATE" -f token="$token" || return 1
    git pull --ff-only origin main && [ -f "$EDL" ]
  }
  run script script-wait write_script
fi
[ -f "$EDL" ] || fail script "no EDL at $EDL"

# Narration: made on the GitHub runner, downloaded here. Missing or incomplete means Kokoro for the whole video on
# this machine (the small fallback voice); the two voices are never mixed.
VOICE_LOCAL="$WORK/render/voice"
fetch_voice() {
  mkdir -p "$VOICE_LOCAL"
  if [ "$LOCAL" = 1 ]; then
    [ -n "$VOICE_SRC" ] && cp "$VOICE_SRC"/* "$VOICE_LOCAL"/
    return 0
  fi
  local id
  # The newest unexpired voice artifact for this date, whichever run made it (the 08:45 UTC schedule or a dispatch).
  id="$(gh api "repos/{owner}/{repo}/actions/artifacts?name=explainer-voice-$DATE&per_page=10" \
      --jq '[.artifacts[] | select(.expired | not)] | sort_by(.created_at) | last | .workflow_run.id // empty')"
  [ -n "$id" ] || { log "no finished script run for $DATE"; return 0; }
  gh run download "$id" -n "explainer-voice-$DATE" -D "$VOICE_LOCAL" || log "voice artifact could not be downloaded"
  return 0
}
run voice-fetch - fetch_voice
if [ "$LOCAL" = 0 ] || [ -n "$VOICE_SRC" ]; then
  if ENGINE_RUNNER="$("$PY" -m agent.explainer.voice_job --date "$DATE" --edl "$EDL" --check "$VOICE_LOCAL" 2>>"$LOG")"; then
    [ -f "$WORK/.done/voice-timed" ] || { "$PY" -m agent.explainer.voice_job --date "$DATE" --edl "$EDL" --check "$VOICE_LOCAL" --record-timing >/dev/null 2>&1; touch "$WORK/.done/voice-timed"; }
    if [ "$ENGINE_RUNNER" = kokoro ]; then export EXPLAINER_VOICE=kokoro; else export EXPLAINER_VOICE=cached; fi
    log "voice: $ENGINE_RUNNER narration from the runner"
  else
    export EXPLAINER_VOICE=kokoro
    log "voice: the runner's narration is missing or incomplete; using Kokoro on this machine"
  fi
fi
[ "$LOCAL" = 0 ] && quit_apps

DRAFT_FLAG=(); [ "$DRAFT" = 1 ] && DRAFT_FLAG=(--draft)
run assets assets "$PY" -m agent.explainer.assets --edl "$EDL" --work "$WORK"
run shots - "$PY" -m agent.explainer.shots --work "$WORK" ${DRAFT_FLAG[@]+"${DRAFT_FLAG[@]}"}
run render - "$PY" -m agent.explainer.render.build --edl "$WORK/edl_resolved.json" --assets "$WORK/assets" \
    --out "$OUT" --work "$WORK/render" --workers "${EXPLAINER_WORKERS:-2}" ${DRAFT_FLAG[@]+"${DRAFT_FLAG[@]}"}
run package package "$PY" -m agent.explainer.package --work "$WORK" --out "$OUT"

if [ "$LOCAL" = 1 ]; then
  log "local run: nothing uploaded. Files are in $OUT"
else
  upload() {
    local tag="explainer-$DATE"
    # A dispatch may have uploaded even though this job lost track of it: never dispatch twice on its own.
    if [ -f "$WORK/.done/upload-dispatched" ]; then
      git pull --ff-only origin main
      if "$PY" -m agent.explainer.history check --date "$DATE" >/dev/null; then
        gh release delete "$tag" --cleanup-tag --yes; return 0
      fi
      log "an earlier run already dispatched the upload and the history has no row: check YouTube and the manual-upload run, then delete $WORK/.done/upload-dispatched to try again"
      return 1
    fi
    gh release view "$tag" >/dev/null 2>&1 || gh release create "$tag" --target main --title "Explainer $DATE" \
        --notes "Files for the nightly explainer upload; deleted after the upload." || return 1
    gh release upload "$tag" "$OUT/video.mp4" "$OUT/title.txt" "$OUT/description.txt" "$OUT/tags.txt" \
        "$OUT/thumbnail.jpg" "$OUT/meta.json" --clobber || return 1
    touch "$WORK/.done/upload-dispatched"
    dispatch_and_wait manual-upload.yml "$tag" -f release_tag="$tag" -f kind=explainer -f date="$DATE" || return 1
    git pull --ff-only origin main
    "$PY" -m agent.explainer.history check --date "$DATE" >/dev/null || { log "upload workflow passed but the history has no row"; return 1; }
    gh release delete "$tag" --cleanup-tag --yes
  }
  run upload upload-wait upload
fi

lock "finished"
log "$("$PY" -m agent.explainer.timing summary)  (job wall time $(( (SECONDS - JOB_T0) / 60 ))m)"
log "=== done ==="
