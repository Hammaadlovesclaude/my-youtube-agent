"""Which explainer topics are used and which days already have an upload.

  content/explainer_history.json   [{date, video_id, topic, wiki_title, title}], one row per upload
  content/explainer/<date>.json    the written EDL (exists before the upload, so it also counts as "used")
  data/explainer/<video_id>.json   the upload record the format comparison reads

  python -m agent.explainer.history check --date 2026-12-19      exit 0 if that day is already uploaded
  python -m agent.explainer.history next-date                      the day a run without a date writes
  python -m agent.explainer.history record --meta meta.json --video-id ID
"""
import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
HISTORY_PATH = os.path.join(ROOT, "content", "explainer_history.json")
EDL_DIR = os.path.join(ROOT, "content", "explainer")
RECORD_DIR = os.path.join(ROOT, "data", "explainer")


def load(path: str = None) -> list[dict]:
    try:
        with open(path or HISTORY_PATH) as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def uploaded(history: list[dict], date: str) -> dict | None:
    return next((h for h in history if h.get("date") == date and h.get("video_id")), None)


def covered(history: list[dict] = None, edl_dir: str = None) -> list[dict]:
    """Topics already made or queued: uploaded rows plus every written EDL (an EDL waiting for its upload counts)."""
    out = [{"topic": h.get("topic", ""), "wiki_title": h.get("wiki_title", "")} for h in (history if history is not None else load())]
    for path in sorted(glob.glob(os.path.join(edl_dir or EDL_DIR, "*.json"))):
        try:
            with open(path) as f:
                e = json.load(f)
            out.append({"topic": e.get("topic", ""), "wiki_title": e.get("wiki_title", "")})
        except (OSError, json.JSONDecodeError):
            pass
    return [c for c in out if c["topic"] or c["wiki_title"]]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def is_repeat(topic: str, wiki_title: str, done: list[dict]) -> bool:
    t, w = _norm(topic), _norm(wiki_title)
    tw = set(t.split())
    for d in done:
        dt, dw = _norm(d["topic"]), _norm(d["wiki_title"])
        if w and w == dw:
            return True
        if t and dt and (t == dt or SequenceMatcher(None, t, dt).ratio() > 0.8):
            return True
        dtw = set(dt.split())
        if len(tw) >= 3 and len(dtw) >= 3 and len(tw & dtw) / len(tw | dtw) >= 0.6:
            return True
    return False


def record_upload(meta: dict, video_id: str, history_path: str = None, record_dir: str = None,
                  now: datetime = None) -> dict:
    """Writes data/explainer/<id>.json and the history row. Idempotent per date: a second call returns the first row."""
    history = load(history_path)
    prior = uploaded(history, meta["date"])
    if prior:
        return prior
    now = now or datetime.now(timezone.utc)
    record = {"format": "explainer", "video_id": video_id, "date": meta["date"], "topic": meta["topic"],
              "wiki_title": meta.get("wiki_title", ""), "title": meta["title"],
              "duration_seconds": meta.get("duration_seconds"), "uploaded_at": now.isoformat(timespec="seconds"),
              "photos": meta.get("photos"), "blender_beats": meta.get("blender_beats"),
              "sources": meta.get("sources", []), "timings": meta.get("timings", {}),
              "voice": meta.get("voice")}
    rdir = record_dir or RECORD_DIR
    os.makedirs(rdir, exist_ok=True)
    with open(os.path.join(rdir, f"{video_id}.json"), "w") as f:
        json.dump(record, f, indent=2)
    row = {"date": meta["date"], "video_id": video_id, "topic": meta["topic"], "wiki_title": meta.get("wiki_title", ""),
           "title": meta["title"], "format": "explainer"}
    history.append(row)
    path = history_path or HISTORY_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(history, f, indent=2)
    return row


CATCH_UP_UTC_HOUR = 13        # the Air's afternoon attempt at the same day's video starts about then


def next_date(now: datetime = None, edl_dir: str = None) -> str:
    """The video a run without a date should write: today's while the Air can still make it and it has no script (the
    morning attempt failed), otherwise tomorrow's. UTC days: a late start after 18:30 UTC, already the next day in
    India, must not skip one."""
    now = now or datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    if now.hour < CATCH_UP_UTC_HOUR and not os.path.exists(os.path.join(edl_dir or EDL_DIR, f"{today}.json")):
        return today
    return (now + timedelta(days=1)).strftime("%Y-%m-%d")


def upload_ids(record_dir: str = None) -> set[str]:
    """Every explainer video id on record (the weekly orphan check must not call them lost uploads)."""
    ids = {h["video_id"] for h in load() if h.get("video_id")} if record_dir is None else set()
    for p in glob.glob(os.path.join(record_dir or RECORD_DIR, "*.json")):
        ids.add(os.path.splitext(os.path.basename(p))[0])
    return ids


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--date", required=True)
    sub.add_parser("next-date")
    r = sub.add_parser("record")
    r.add_argument("--meta", required=True)
    r.add_argument("--video-id", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "next-date":
        print(next_date())
        return 0
    if args.cmd == "check":
        row = uploaded(load(), args.date)
        print(f"uploaded {row['video_id']}" if row else "not uploaded")
        return 0 if row else 1
    with open(args.meta) as f:
        meta = json.load(f)
    print(json.dumps(record_upload(meta, args.video_id)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
