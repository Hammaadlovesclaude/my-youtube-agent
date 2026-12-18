"""Narration for one day's script, made on the GitHub runner (the 8 GB Air cannot hold the 1.7B voice model).

  python -m agent.explainer.voice_job --date 2026-12-19 --out voice-out

Voices every beat of content/explainer/<date>.json (Qwen3-TTS on the runner's CPU, Kokoro for the whole video if
Qwen fails; a video never mixes the two) and writes the WAVs, named exactly as the renderer's voice cache names
them, plus manifest.json {engine, model, beats: [{chapter, beat, file, seconds}], synth_seconds}. The Air
downloads that folder into its voice cache and never synthesises anything itself.
"""
import argparse
import json
import os
import sys
import time

from . import history, schema, timing
from .render import voice


def run(edl: dict, out: str) -> dict:
    os.makedirs(out, exist_ok=True)
    schema.normalize(edl)
    chapters = edl["chapters"]
    t0 = time.time()
    paths = voice.synth_beats(chapters, out)
    synth = time.time() - t0
    beats = []
    for ci, row in enumerate(paths):
        for bi, p in enumerate(row):
            x, sr = voice.read_wav(p)
            beats.append({"chapter": ci, "beat": bi, "file": os.path.basename(p), "seconds": round(len(x) / sr, 3)})
    manifest = {"date": edl.get("date"), "engine": voice.ENGINE,
                "model": voice.QWEN_MODEL if voice.ENGINE == "qwen" else f"kokoro:{voice.VOICE}",
                "beats": beats, "speech_seconds": round(sum(b["seconds"] for b in beats), 1),
                "synth_seconds": round(synth, 1)}
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    # the job file the worker leaves behind is not part of the delivery
    for junk in ("qwen_jobs.json",):
        if os.path.exists(os.path.join(out, junk)):
            os.remove(os.path.join(out, junk))
    return manifest


def check(manifest: dict, edl: dict, folder: str) -> list[str]:
    """Problems with a delivered voice folder (empty list = every beat of this script has its file)."""
    want = sum(len(ch["beats"]) for ch in edl["chapters"])
    problems = []
    if len(manifest.get("beats", [])) != want:
        problems.append(f"manifest has {len(manifest.get('beats', []))} beats, the script has {want}")
    for b in manifest.get("beats", []):
        if not os.path.exists(os.path.join(folder, b["file"])):
            problems.append(f"missing {b['file']}")
    if manifest.get("engine") not in ("qwen", "kokoro"):
        problems.append(f"unknown engine {manifest.get('engine')!r}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--edl", default=None)
    ap.add_argument("--check", metavar="FOLDER", help="check a delivered voice folder and print its engine")
    ap.add_argument("--record-timing", action="store_true", help="with --check: note the runner's synth time")
    args = ap.parse_args(argv)
    path = args.edl or os.path.join(history.EDL_DIR, f"{args.date}.json")
    with open(path) as f:
        edl = json.load(f)
    if args.check:
        try:
            with open(os.path.join(args.check, "manifest.json")) as f:
                manifest = json.load(f)
        except (OSError, ValueError) as e:
            print(f"no usable manifest: {e}", file=sys.stderr)
            return 1
        problems = check(manifest, edl, args.check)
        if problems:
            print("; ".join(problems[:5]), file=sys.stderr)
            return 1
        if args.record_timing:
            timing.record("info_voice_on_runner", manifest.get("synth_seconds", 0))
        print(manifest["engine"])
        return 0
    if not args.out:
        ap.error("--out is required")
    manifest = run(edl, args.out)
    print(f"[voice_job] {manifest['engine']}: {len(manifest['beats'])} beats, {manifest['speech_seconds']:.0f}s of speech "
          f"in {manifest['synth_seconds']:.0f}s")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 - one clear red line in the run
        print(f"::error::explainer voice: {type(e).__name__}: {e}")
        sys.exit(1)
