"""Compare the video formats the channel runs side by side: the normal long-form (data/longform/) and the
nightly explainer (data/explainer/).

  python scripts/compare_formats.py              print the table from the saved stats (data/format_stats.json)
  python scripts/compare_formats.py --refresh    first read per-day numbers from the YouTube Analytics API

Per format: videos, median views in the first day / 3 days / 7 days (only videos old enough for that window),
and the average view duration (minutes watched per view over the first 7 days) with its share of the video length.
Analytics reports calendar days, so "first day" is the upload day and is approximate; a window with no data is n/a.
Run weekly from weekly.yml; a refresh that cannot reach the API just prints what is cached.
"""
import argparse
import glob
import json
import os
import statistics
import sys
from datetime import date, datetime, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..")
STATS_PATH = os.path.join(ROOT, "data", "format_stats.json")
WINDOWS = ((1, "1st day"), (3, "3 days"), (7, "7 days"))


def load_videos(root: str = ROOT) -> list[dict]:
    """[{format, video_id, date, duration, title}] from the long-form and explainer records."""
    videos = []
    for path in glob.glob(os.path.join(root, "data", "longform", "*", "*.json")):
        r = json.load(open(path))
        if r.get("video_id"):
            videos.append({"format": "long-form", "video_id": r["video_id"], "date": r["rendered_at"][:10],
                           "duration": r.get("duration_seconds"), "title": r.get("title", "")})
    for path in glob.glob(os.path.join(root, "data", "explainer", "*.json")):
        r = json.load(open(path))
        if r.get("video_id"):
            videos.append({"format": "explainer", "video_id": r["video_id"], "date": r["uploaded_at"][:10],
                           "duration": r.get("duration_seconds"), "title": r.get("title", "")})
    return sorted(videos, key=lambda v: v["date"])


def window_views(days: list[dict], upload: str, n: int, today: date) -> int | None:
    """Views in the first n calendar days from the upload day, or None while that window is not complete."""
    start = date.fromisoformat(upload)
    if (today - start).days < n:
        return None
    total, seen = 0, 0
    for d in days:
        if 0 <= (date.fromisoformat(d["day"]) - start).days < n:
            total += d["views"]
            seen += 1
    return total if seen else None


def avg_view_duration(days: list[dict], upload: str) -> float | None:
    """Seconds watched per view over the first 7 days (all views, weighted), or None without views."""
    start = date.fromisoformat(upload)
    rows = [d for d in days if 0 <= (date.fromisoformat(d["day"]) - start).days < 7]
    views = sum(d["views"] for d in rows)
    return sum(d["minutes"] for d in rows) * 60 / views if views else None


def summarize(videos: list[dict], stats: dict, today: date) -> dict:
    out = {}
    for fmt in sorted({v["format"] for v in videos}):
        mine = [v for v in videos if v["format"] == fmt]
        row = {"count": len(mine), "windows": {}, "avg_duration": None, "pct_of_length": None, "measured": 0}
        per_window = {n: [] for n, _ in WINDOWS}
        durations, shares = [], []
        for v in mine:
            days = (stats.get(v["video_id"]) or {}).get("days")
            if not days:
                continue
            row["measured"] += 1
            for n, _ in WINDOWS:
                w = window_views(days, v["date"], n, today)
                if w is not None:
                    per_window[n].append(w)
            a = avg_view_duration(days, v["date"])
            if a is not None:
                durations.append(a)
                if v.get("duration"):
                    shares.append(a / v["duration"])
        for n, _ in WINDOWS:
            row["windows"][n] = statistics.median(per_window[n]) if per_window[n] else None
            row.setdefault("window_n", {})[n] = len(per_window[n])
        row["avg_duration"] = statistics.median(durations) if durations else None
        row["pct_of_length"] = statistics.median(shares) if shares else None
        out[fmt] = row
    return out


def render(summary: dict) -> str:
    def num(x, fmt="{:.0f}"):
        return "n/a" if x is None else fmt.format(x)
    head = f"{'format':<10}{'videos':>7}{'measured':>9}" + "".join(f"{label:>13}" for _, label in WINDOWS) + \
           f"{'avg view (s)':>14}{'% of length':>13}"
    lines = ["Format comparison (median views per video, windows count only videos old enough)", head]
    for fmt, r in summary.items():
        cells = "".join(f"{num(r['windows'][n]) + ' (' + str(r['window_n'][n]) + ')':>13}" for n, _ in WINDOWS)
        pct = "n/a" if r["pct_of_length"] is None else f"{r['pct_of_length']:.0%}"
        lines.append(f"{fmt:<10}{r['count']:>7}{r['measured']:>9}{cells}{num(r['avg_duration']):>14}{pct:>13}")
    if not summary:
        lines.append("(no long-form or explainer videos on record yet)")
    return "\n".join(lines)


def load_stats(path: str = STATS_PATH) -> dict:
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


def refresh(videos: list[dict], stats: dict, today: date, fetch=None) -> int:
    """Reads per-day numbers for videos whose first week is not fully cached. Returns how many were fetched."""
    if fetch is None:
        from agent import youtube_stats
        fetch = youtube_stats.fetch_daily
    n = 0
    for v in videos:
        age = (today - date.fromisoformat(v["date"])).days
        cached = stats.get(v["video_id"], {})
        if cached.get("days") and cached.get("age_days", 0) >= 8:
            continue            # first week is final
        got = fetch(v["video_id"], v["date"], today.isoformat())
        if got.get("available"):
            stats[v["video_id"]] = {"days": got["days"], "age_days": age, "fetched": today.isoformat()}
            n += 1
        else:
            print(f"[compare] {v['video_id']}: {got.get('reason')}")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="read per-day numbers from the Analytics API first")
    args = ap.parse_args(argv)
    today = datetime.now(timezone.utc).date()
    videos, stats = load_videos(), load_stats()
    if args.refresh:
        try:
            if refresh(videos, stats, today):
                with open(STATS_PATH, "w") as f:
                    json.dump(stats, f, indent=1, sort_keys=True)
        except Exception as e:  # noqa: BLE001 - the weekly run must not fail over a comparison
            print(f"[compare] refresh skipped: {type(e).__name__}: {e}")
    print(render(summarize(videos, stats, today)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
