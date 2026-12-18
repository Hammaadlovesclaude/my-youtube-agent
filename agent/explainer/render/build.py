"""Render an EDL + its assets into video.mp4, contact_sheet.jpg and timeline.json.

  python -m agent.explainer.render.build --edl e.json --assets assets/ --out out/ [--draft] [--workers 3]
"""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from .. import timing
from . import audio, compose, voice
from .media import PHOTO_EXT, VIDEO_EXT, Clip, find_asset, first_use_offsets
from .timeline import build_timeline
from .tools import FFMPEG, FFPROBE

VIDEO_TYPES = ("blender", "gemini")


def make_plan(edl, durations, args):
    tl = build_timeline(durations)
    flat = [(ci, bi, b) for ci, ch in enumerate(edl["chapters"]) for bi, b in enumerate(ch["beats"])]
    offsets = first_use_offsets([(b["visual"]["type"], b["visual"].get("asset")) for _, _, b in flat])
    for beat, (ci, bi, b), off in zip(tl["beats"], flat, offsets):
        beat["visual"] = b["visual"]
        beat["say"] = b["say"]
        beat["chapter_title"] = edl["chapters"][ci]["title"]
        beat["chapter_first"] = bi == 0
        beat["offset_frac"] = off
    tl.update({"W": 960 if args.draft else 1920, "H": 540 if args.draft else 1080, "draft": args.draft,
               "assets_dir": str(Path(args.assets).resolve()), "n_chapters": len(edl["chapters"]),
               "title": edl.get("title", "")})
    return tl


def missing_assets(plan):
    seen, missing = set(), []
    for b in plan["beats"]:
        v = b["visual"]
        if v["type"] in ("photo",) + VIDEO_TYPES and v.get("asset") not in seen:
            exts = PHOTO_EXT if v["type"] == "photo" else VIDEO_EXT
            if not find_asset(plan["assets_dir"], v["asset"], exts):
                missing.append(v["asset"])
            seen.add(v.get("asset"))
    return missing


def warn_missing(plan):
    missing = missing_assets(plan)
    for name in missing:
        print(f"WARNING: missing asset '{name}' -> rendering a MISSING frame")
    return missing


def write_timeline(plan, out_dir):
    rows = [{"beat": b["index"], "chapter": b["chapter"], "chapter_title": b["chapter_title"],
             "start": round(b["start"], 4), "end": round(b["end"], 4), "audio_start": round(b["audio_start"], 4),
             "visual": b["visual"], "say": b["say"]} for b in plan["beats"]]
    json.dump({"duration": plan["duration"], "fps": plan["fps"], "total_frames": plan["total_frames"], "beats": rows},
              open(Path(out_dir) / "timeline.json", "w"), indent=1)


def contact_sheet(video, beats, out_path, tmp, cols=6):
    from PIL import Image, ImageDraw
    from .design import _font
    tw, th = 480, 270
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)

    def grab(b):
        t = b["start"] + 0.6 * (b["end"] - b["start"])
        p = tmp / f"{b['index']:03d}.jpg"
        subprocess.run([FFMPEG, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={tw}:{th}", "-q:v", "3", str(p)], check=True)
        return p

    with ThreadPoolExecutor(8) as ex:
        paths = list(ex.map(grab, beats))
    rows = (len(beats) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (16, 18, 21))
    f = _font("text", 30, 800)
    for n, (b, p) in enumerate(zip(beats, paths)):
        im = Image.open(p)
        x, y = (n % cols) * tw, (n // cols) * th
        sheet.paste(im, (x, y))
        d = ImageDraw.Draw(sheet)
        d.rectangle([x, y + th - 40, x + 64, y + th], fill=(16, 18, 21))
        d.text((x + 10, y + th - 37), str(b["index"]), font=f, fill=(200, 240, 49))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(16, 18, 21), width=1)
    sheet.save(out_path, quality=88)


class MissingAssets(RuntimeError):
    pass


def build(args) -> dict:
    t0 = time.time()
    out_dir, work = Path(args.out), Path(args.work)
    out_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    edl = json.load(open(args.edl))

    # 1. voice + timeline
    with timing.timed("voice"):
        wavs = voice.synth_beats(edl["chapters"], work / "voice")
    durations = [[voice.read_wav(p)[0].shape[0] / voice.SAMPLE_RATE for p in row] for row in wavs]
    plan = make_plan(edl, durations, args)
    suffix = ("_draft" if args.draft else "") + (f"_ch{args.only_chapter}" if args.only_chapter is not None else "")
    plan_path = work / f"plan{suffix}.json"
    json.dump(plan, open(plan_path, "w"))
    write_timeline(plan, out_dir)
    print(f"[plan] {len(plan['beats'])} beats, {plan['duration']:.1f}s ({plan['total_frames']} frames), "
          f"{'draft ' if args.draft else ''}{plan['W']}x{plan['H']}  (voice+timeline {time.time() - t0:.0f}s)")
    missing = warn_missing(plan)
    if missing and not args.allow_missing:
        raise MissingAssets(f"{len(missing)} asset(s) missing: {', '.join(sorted(set(missing)))}")

    # 2. normalise video clips once (workers then only read JPEGs)
    seen = set()
    for b in plan["beats"]:
        v = b["visual"]
        if v["type"] in VIDEO_TYPES and v.get("asset") not in seen:
            seen.add(v.get("asset"))
            p = find_asset(plan["assets_dir"], v["asset"], VIDEO_EXT)
            if p:
                Clip(p, plan["W"], plan["H"], work / "clips")

    # 3. chapters in parallel
    chapters = list(range(plan["n_chapters"])) if args.only_chapter is None else [args.only_chapter]
    ch_dir = work / ("chapters_draft" if args.draft else "chapters")
    ch_dir.mkdir(exist_ok=True)
    frames_of = {c: sum(b["end_frame"] - b["start_frame"] for b in plan["beats"] if b["chapter"] == c) for c in chapters}
    jobs = [(str(plan_path), c, str(ch_dir / f"ch_{c}.mp4")) for c in sorted(chapters, key=lambda c: -frames_of[c])]
    t1 = time.time()
    print(f"[render] {len(jobs)} chapter(s), {sum(frames_of.values())} frames, {min(args.workers, len(jobs))} workers")
    results = []
    with get_context("spawn").Pool(min(args.workers, len(jobs))) as pool:
        for r in pool.imap_unordered(compose.render_chapter, jobs):
            results.append(r)
            print(f"[render] chapter {r['chapter']} done: {r['frames']} frames in {r['seconds']:.0f}s "
                  f"({r['frames'] / r['seconds']:.1f} fps)", flush=True)
    t_render = time.time() - t1
    timing.record("render", t_render)
    first = next((r for r in results if r["chapter"] == chapters[0]), results[0])
    print(f"[render] first chapter ({first['chapter']}): {first['frames']} frames in {first['seconds']:.0f}s "
          f"-> {first['frames'] / first['seconds']:.1f} fps per worker; all chapters {t_render:.0f}s wall")

    # 4. concat + audio mux
    video_only = work / f"video_only{suffix}.mp4"
    lst = work / f"concat{suffix}.txt"
    lst.write_text("".join(f"file '{ch_dir / f'ch_{c}.mp4'}'\n" for c in chapters))
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(video_only)], check=True)
    mix_path, info = audio.build_mix(plan, wavs, work)
    print(f"[audio] voice {info['voice_lufs']:.1f} LUFS, music {info['music']} gain x{info['music_gain']:.3f}")
    af = audio.loudnorm_filter(mix_path)
    if args.only_chapter is not None:
        final = out_dir / f"chapter_{args.only_chapter}{'_draft' if args.draft else ''}.mp4"
    else:
        final = out_dir / ("video_draft.mp4" if args.draft else "video.mp4")
    cmd = [FFMPEG, "-y", "-v", "error", "-i", str(video_only)]
    if args.only_chapter is not None:
        bs = [b for b in plan["beats"] if b["chapter"] == args.only_chapter]
        a, z = bs[0]["start"], bs[-1]["end"]
        cmd += ["-ss", f"{a:.3f}", "-t", f"{z - a:.3f}"]
    cmd += ["-i", str(mix_path), "-af", af, "-ar", "48000", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest", str(final)]
    subprocess.run(cmd, check=True)
    lufs, tp = audio.measure(final)
    print(f"[audio] final mix {lufs:.1f} LUFS, true peak {tp:.1f} dBTP")

    # 5. contact sheet from the finished file
    beats = [b for b in plan["beats"] if args.only_chapter is None or b["chapter"] == args.only_chapter]
    if args.only_chapter is not None:
        a = beats[0]["start"]
        beats = [dict(b, start=b["start"] - a, end=b["end"] - a) for b in beats]
    cs = out_dir / ("contact_sheet" + suffix + ".jpg")
    contact_sheet(final, beats, cs, work / "contact")
    dur = float(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(final)],
                               capture_output=True, text=True).stdout)
    print(f"[done] {final.name} {dur:.2f}s (plan {plan['duration']:.2f}s) in {time.time() - t0:.0f}s total; {cs}")
    chapters = []
    for ci, ch in enumerate(edl["chapters"]):
        first = next(b for b in plan["beats"] if b["chapter"] == ci)
        chapters.append({"title": ch["title"], "start": 0.0 if ci == 0 else first["audio_start"]})
    return {"video": str(final), "duration": dur, "contact_sheet": str(cs), "chapters": chapters,
            "music": info["music"], "lufs": lufs, "voice": voice.ENGINE}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--edl", required=True)
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=None, help="scratch folder (default: <out>/work)")
    ap.add_argument("--only-chapter", type=int, default=None)
    ap.add_argument("--draft", action="store_true", help="960x540, fast")
    ap.add_argument("--workers", type=int, default=int(os.getenv("EXPLAINER_WORKERS", "3")))
    ap.add_argument("--allow-missing", action="store_true", help="render a red MISSING frame instead of failing")
    args = ap.parse_args(argv)
    args.work = args.work or str(Path(args.out) / "work")
    result = build(args)
    json.dump(result, open(Path(args.out) / "build.json", "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
