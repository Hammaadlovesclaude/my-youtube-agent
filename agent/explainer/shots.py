"""Air step: render the 3D beats of an EDL with Blender, one shot at a time.

  python -m agent.explainer.shots --work workdir/explainer/2026-12-19 [--draft]

Reads <work>/edl_resolved.json and writes <work>/assets/<template>_<n>.mp4. A shot that fails to render turns
its beat into a motion graphic, and the EDL file is updated, so the render never meets a missing clip.
"""
import argparse
import json
import os
import sys
import time

from . import schema, timing
from .blender import driver


MAX_SHOTS = schema.BLENDER_MAX_BEATS


def render_all(edl: dict, assets_dir: str, draft: bool = False, render=None) -> list[str]:
    render = render or driver.render_shot
    flat = schema.beats(edl)
    log, shots = [], 0
    for i, b in enumerate(flat):
        v = b["visual"]
        if v.get("type") != "blender":
            continue
        shots += 1
        if shots > MAX_SHOTS:     # a script written before the cap: the extra 3D beats become motion graphics
            before = flat[i - 1]["visual"] if i else None
            after = flat[i + 1]["visual"] if i + 1 < len(flat) else None
            b["visual"] = schema.fallback_visual(b["say"], before, after)
            log.append(f"beat {i}: more than {MAX_SHOTS} 3D shots in the video; used {b['visual']['kind']}")
            continue
        out = os.path.join(assets_dir, f"{v['asset']}.mp4")
        t0 = time.time()
        try:
            render(v["template"], v.get("params", {}), out, draft)
            took = time.time() - t0
            timing.record(f"blender_{v['asset']}", took)
            print(f"[shots] {v['asset']} done in {took:.0f}s", flush=True)
        except Exception as e:  # noqa: BLE001 - one shot must not cost the video
            before = flat[i - 1]["visual"] if i else None
            after = flat[i + 1]["visual"] if i + 1 < len(flat) else None
            b["visual"] = schema.fallback_visual(b["say"], before, after)
            log.append(f"beat {i}: 3D shot {v['asset']} failed ({str(e)[:200]}); used {b['visual']['kind']}")
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--draft", action="store_true")
    args = ap.parse_args(argv)
    path = os.path.join(args.work, "edl_resolved.json")
    with open(path) as f:
        edl = json.load(f)
    log = render_all(edl, os.path.join(args.work, "assets"), args.draft)
    for line in log:
        print(f"::warning::{line}")
    with open(path, "w") as f:
        json.dump(edl, f, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
