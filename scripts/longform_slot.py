"""Decide what one automatic long-form run should do: two videos a day, five Shorts in all.

GitHub's timer runs late or not at all, so each slot is fired twice (the Mac's
dispatch and a fallback cron). This counts today's uploads in the history and
skips a run whose slot is already filled, so the backup never double-posts and
a failed run is retried by the next trigger.
Prints GitHub step outputs: go, shorts.
"""
import json
import os
import sys
from datetime import datetime, timezone

HISTORY = os.path.join(os.path.dirname(__file__), "..", "content", "longform_history.json")
# (UTC hour the slot opens, Shorts cut from that slot's video)
SLOTS = [(11, 3), (15, 2)]


def decide(history: list, now: datetime) -> tuple[bool, int]:
    today = now.strftime("%Y-%m-%d")
    done = sum(1 for h in history if h.get("date") == today and h.get("video_id"))
    due = sum(1 for hour, _ in SLOTS if now.hour >= hour) or 1
    if done >= min(due, len(SLOTS)):
        return False, 0
    return True, SLOTS[done][1]


def main() -> int:
    try:
        with open(HISTORY) as f:
            history = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        history = []
    go, shorts = decide(history, datetime.now(timezone.utc))
    print(f"go={'true' if go else 'false'}")
    print(f"shorts={shorts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
