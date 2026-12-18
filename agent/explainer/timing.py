"""Step timings of the nightly Air job.

record() adds seconds to <EXPLAINER_WORK>/timings.json (summed, so a resumed run keeps earlier steps) and appends
a row to the CSV (EXPLAINER_TIMINGS_CSV, default ~/Library/Logs/explainer-timings.csv). It does nothing when
EXPLAINER_WORK is unset, so tests and one-off runs stay quiet.

  python -m agent.explainer.timing record --step assets --seconds 41
  python -m agent.explainer.timing summary        # TOTAL 1h23m (voice 31m, blender 28m, ...)
"""
import argparse
import csv
import json
import os
import sys
import time
from contextlib import contextmanager


def _paths():
    work = os.getenv("EXPLAINER_WORK")
    csv_path = os.path.expanduser(os.getenv("EXPLAINER_TIMINGS_CSV", "~/Library/Logs/explainer-timings.csv"))
    return work, csv_path


def load(work: str) -> dict:
    try:
        with open(os.path.join(work, "timings.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def record(step: str, seconds: float) -> None:
    work, csv_path = _paths()
    if not work:
        return
    os.makedirs(work, exist_ok=True)
    data = load(work)
    data[step] = round(data.get(step, 0) + seconds, 1)
    with open(os.path.join(work, "timings.json"), "w") as f:
        json.dump(data, f, indent=1)
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "a", newline="") as f:
        csv.writer(f).writerow([os.getenv("EXPLAINER_DATE", ""), step, round(seconds, 1)])


@contextmanager
def timed(step: str):
    t = time.time()
    try:
        yield
    finally:
        record(step, time.time() - t)


def human(seconds: float) -> str:
    s = int(round(seconds))
    h, m = s // 3600, s % 3600 // 60
    return f"{h}h{m:02d}m" if h else (f"{m}m" if m else f"{s}s")


def summary(data: dict) -> str:
    """Steps starting with "info_" happened elsewhere (the voice on the GitHub runner, inside script-wait):
    shown after the total, never added to it."""
    own = {k: v for k, v in data.items() if not k.startswith("info_")}
    groups = {}
    for k, v in own.items():
        g = "blender" if k.startswith("blender") else k
        groups[g] = groups.get(g, 0) + v
    parts = ", ".join(f"{k} {human(v)}" for k, v in sorted(groups.items(), key=lambda kv: -kv[1]))
    extra = "".join(f"; {k[5:].replace('_', ' ')} {human(v)} (not in total)" for k, v in data.items() if k.startswith("info_"))
    return f"TOTAL {human(sum(own.values()))} ({parts}){extra}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--step", required=True)
    r.add_argument("--seconds", type=float, required=True)
    sub.add_parser("summary")
    args = ap.parse_args(argv)
    if args.cmd == "record":
        record(args.step, args.seconds)
    else:
        print(summary(load(_paths()[0] or ".")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
