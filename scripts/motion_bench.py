"""
Per-stage timings for the motion-graphics render path, and an estimate of the GitHub runner's time.

  python scripts/motion_bench.py             capture + blend + composite/encode + a short end-to-end render
  python scripts/motion_bench.py capture     Chromium frame cost for every graphic type, both sizes
  python scripts/motion_bench.py blend       numpy cost of every transition style, both sizes
  python scripts/motion_bench.py pipeline    ken-burns, alpha composite and encoder cost per frame
  python scripts/motion_bench.py e2e [chapters] [seconds] [workers]   chapter jobs through render._run_jobs

Environment: RUNNER_SLOWDOWN (default 2.5): how many times slower than this machine the 4-vCPU runner is.
MOTION_BENCH_DIR: scratch folder for the e2e videos (default: a temp folder, removed afterwards).
"""
import os
import random
import shutil
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("MOTION_REVIEW_DIR", tempfile.gettempdir())

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from agent.longform import render  # noqa: E402
from agent.longform.motion import catalog, renderer, samples, transitions  # noqa: E402

import motion_review  # noqa: E402

SIZES = [(1920, 1080), (1080, 1920)]
LOOK = {"theme": "spec", "accent": 0, "personality": "snappy"}
SLOWDOWN = float(os.getenv("RUNNER_SLOWDOWN", "2.5"))
RUNNER_CPUS = 4

# One day's output: a ~5 min long-form, 3 clip Shorts cut from it, 2 standalone Shorts (longform.yml).
LONGFORM_S, CLIP_SHORTS, CLIP_S, STANDALONE_SHORTS, STANDALONE_S = 300, 3, 45, 2, 45
GRAPHIC_SHARE = .35        # of the video's frames; mirrors plan_chapter's mix of photos, clips and graphics


def ms(x):
    return f"{x * 1000:6.1f} ms"


def stage_capture():
    r = renderer.get_renderer()
    if r is None:
        print("Chromium is not available: nothing to measure")
        return {}
    print("== Chromium: one 4.0 s graphic (+0.5 s transition tail) per type, variant 0, 30 fps")
    shoot, counts, per_size = r.shoot, {"n": 0, "t": 0.0}, {}

    def timed(page, cdp, t):
        a = time.perf_counter()
        img = shoot(page, cdp, t)
        counts["n"] += 1
        counts["t"] += time.perf_counter() - a
        return img
    r.shoot = timed
    try:
        for size in SIZES:
            frames = captured = 0
            wall = 0.0
            worst = (0, "")
            for typ, (kind, _, _) in catalog.TYPES.items():
                spec = renderer.build_spec(typ, 0, samples.sample_for_kind(kind), size, LOOK, 4.0)
                counts.update(n=0, t=0.0)
                n = int(round(4.5 * renderer.FPS))
                a = time.perf_counter()
                try:
                    for _ in r.frames(spec, n):
                        pass
                except renderer.MotionError as e:    # callouts needs a photo; the e2e stage covers it
                    print("   skipped", typ, e)
                    continue
                dt = time.perf_counter() - a
                frames += n
                captured += counts["n"]
                wall += dt
                if dt > worst[0]:
                    worst = (dt, typ)
            per_cap = wall / max(captured, 1)
            per_out = wall / max(frames, 1)
            per_size[size] = per_out
            print(f"   {size[0]}x{size[1]}: {captured}/{frames} frames really captured ({captured / frames:.0%}); "
                  f"{ms(per_cap)} per captured frame, {ms(per_out)} per output frame "
                  f"(mount + capture + decode, all types); slowest type {worst[1]} {worst[0]:.2f} s")
    finally:
        r.shoot = shoot
    return per_size


def stage_blend():
    print("== Transitions: numpy blend of two full frames")
    out = {}
    for size in SIZES:
        a = Image.new("RGB", size, (30, 60, 120))
        b = Image.effect_noise(size, 80).convert("RGB")
        ctx = {"accent": (255, 80, 40), "ink": (240, 240, 240), "shape": "rect", "dir": 1, "seed": 7}
        times = {}
        for style in transitions.NAMES:
            ts = []
            for p in (.2, .5, .8):
                t0 = time.perf_counter()
                transitions.blend(style, a, b, p, ctx)
                ts.append(time.perf_counter() - t0)
            times[style] = statistics.mean(ts)
        worst = max(times, key=times.get)
        out[size] = statistics.mean(times.values())
        print(f"   {size[0]}x{size[1]}: mean {ms(out[size])} per frame, slowest {worst} {ms(times[worst])}")
    return out


def stage_pipeline(photo_dir):
    print("== Per-frame work around the graphics (1920x1080)")
    size = (1920, 1080)
    photos = motion_review.placeholder_photos(photo_dir, 1)
    n = 60
    t0 = time.perf_counter()
    for _ in render._ken_burns(photos[0], n / 30, size, 1, 5):
        pass
    kb = (time.perf_counter() - t0) / n
    frame = Image.new("RGB", size, (30, 60, 120))
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    t0 = time.perf_counter()
    for _ in range(n):
        f = frame.convert("RGBA")
        f.alpha_composite(overlay)
        f.convert("RGB")
    comp = (time.perf_counter() - t0) / n
    enc = render._Encoder(os.path.join(photo_dir, "enc.mp4"), size)
    noise = Image.fromarray(np.random.default_rng(1).integers(0, 255, (size[1], size[0], 3), dtype=np.uint8))
    t0 = time.perf_counter()
    for _ in range(n):
        enc.write(noise)
    enc.close()
    en = (time.perf_counter() - t0) / n
    print(f"   ken-burns photo frame {ms(kb)}   RGBA composite {ms(comp)}   encoder write (noisy worst case) {ms(en)}")
    return {"kenburns": kb, "composite": comp, "encode": en}


def stage_e2e(chapters=6, seconds=30.0, workers=4, size=(1920, 1080)):
    """Chapter jobs exactly as render_longform builds them (parallel worker processes), photos + graphics + transitions."""
    work = os.getenv("MOTION_BENCH_DIR") or tempfile.mkdtemp(prefix="motion-bench-")
    os.makedirs(work, exist_ok=True)
    print(f"== End to end: {chapters} chapters x {seconds:.0f} s at {size[0]}x{size[1]}, {workers} worker processes")
    photos = motion_review.placeholder_photos(work)
    kinds = [k for k in catalog.KINDS if k != "callouts"]
    rnd = random.Random(3)
    jobs, shots_all, start, g_frames = [], [], 0.0, 0
    for i in range(chapters):
        shots, t = [], 0.0
        while t < seconds - .01:
            graphic = rnd.random() < GRAPHIC_SHARE / (GRAPHIC_SHARE + (1 - GRAPHIC_SHARE) * 3.6 / 2.6)
            kind = rnd.choice(kinds)
            d = min((max(catalog.min_seconds(kind), 3.4) + rnd.random()) if graphic else 2.2 + rnd.random() * .8, seconds - t)
            if graphic:
                shots.append({"kind": "card" if kind == "title" else kind, "visual": samples.sample_for_kind(kind), "duration": d})
                g_frames += int(d * 30)
            else:
                shots.append(motion_review.media_shot(photos[len(shots) % len(photos)], d, len(shots)))
            t += d
        if shots[-1]["duration"] < .4 and len(shots) > 1:
            shots[-2]["duration"] += shots.pop()["duration"]
        shots_all.append(shots)
        jobs.append({"chapter": {"title": f"c{i}", "duration": seconds, "claims": []}, "shots": shots, "size": size, "index": i,
                     "start": start, "seed": i * 97, "overlays": [], "out": os.path.join(work, f"b{i}.mp4")})
        start += seconds
    render._decorate(shots_all, [j["chapter"] for j in jobs], jobs, LOOK, 11)
    os.environ["LONGFORM_WORKERS"] = str(workers)
    t0 = time.perf_counter()
    render._run_jobs(jobs)
    wall = time.perf_counter() - t0
    total = int(chapters * seconds * 30)
    print(f"   {chapters * seconds:.0f} s of video in {wall:.1f} s wall = {total / wall:.0f} video frames/s overall "
          f"({g_frames / total:.0%} of the frames are graphics)")
    if not os.getenv("MOTION_BENCH_DIR"):
        shutil.rmtree(work, ignore_errors=True)
    return total / wall


def estimate(fps_overall, workers):
    """The day's whole video render on the runner, from the measured overall frames/s with `workers` processes.

    The long-form's chapters render in parallel; Shorts are one chapter each (render_short runs a single job in
    the main process), so they only get one worker's share of the machine."""
    long_frames = LONGFORM_S * 30
    short_frames = (CLIP_SHORTS * CLIP_S + STANDALONE_SHORTS * STANDALONE_S) * 30
    per_worker = fps_overall / workers
    long_s = long_frames / fps_overall * SLOWDOWN * workers / RUNNER_CPUS
    shorts_s = short_frames / per_worker * SLOWDOWN
    print("== Estimate for one day's output on the runner "
          f"(x{SLOWDOWN} slower than here, {RUNNER_CPUS} vCPUs)")
    print(f"   long-form {LONGFORM_S} s:  ~{long_s / 60:.1f} min   Shorts ({CLIP_SHORTS}x{CLIP_S} s clips + {STANDALONE_SHORTS}x{STANDALONE_S} s standalone, one worker each):"
          f"  ~{shorts_s / 60:.1f} min   total ~{(long_s + shorts_s) / 60:.1f} min   (target: motion graphics < 15 min)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    a = sys.argv[2:]
    tmp = tempfile.mkdtemp(prefix="motion-bench-")
    try:
        if cmd in ("all", "capture"):
            stage_capture()
        if cmd in ("all", "blend"):
            stage_blend()
        if cmd in ("all", "pipeline"):
            stage_pipeline(tmp)
        if cmd in ("all", "e2e"):
            n = int(a[0]) if a else 6
            w = int(a[2]) if len(a) > 2 else RUNNER_CPUS
            fps = stage_e2e(chapters=n, seconds=float(a[1]) if len(a) > 1 else 30.0, workers=w)
            estimate(fps, w)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
