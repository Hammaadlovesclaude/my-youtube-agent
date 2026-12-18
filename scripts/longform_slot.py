"""Decide what one automatic long-form run should do: ONE long video a day (slot 1) with one Short cut from it
and two standalone Shorts; slot 2 makes no long video, only two standalone Shorts, so the day still has five
Shorts. The other long video of the day is the nightly explainer (agent/explainer), an A/B test of the two formats.

GitHub's timer runs late or not at all, so each slot is fired twice (the Mac's
dispatch and a fallback cron). This reads today's uploads from the histories
and skips a run whose slot is already filled, so the backup never double-posts and
a failed run is retried by the next trigger.
Prints GitHub step outputs: go, longform, shorts, standalone.
"""
import json
import os
import sys
from datetime import datetime, timezone

HISTORY = os.path.join(os.path.dirname(__file__), "..", "content", "longform_history.json")
SHORTS_HISTORY = os.path.join(os.path.dirname(__file__), "..", "content", "shorts_history.json")
# Slot 1: the long video, Shorts cut from it, standalone Shorts on other stories.
CLIPS, STANDALONE = 1, 2
# Slot 2 (UTC hour it opens): standalone Shorts only. The day's target is the standalone Shorts of both slots.
SECOND_SLOT_HOUR = 15
DAY_STANDALONE = 2 * STANDALONE


def _today(rows: list, today: str, key: str = "video_id") -> int:
    return sum(1 for h in rows if h.get("date") == today and h.get(key))


def decide(history: list, now: datetime, shorts_history: list = ()) -> tuple[bool, bool, int, int]:
    """(go, make the long video, clip Shorts, standalone Shorts)."""
    today = now.strftime("%Y-%m-%d")
    if not _today(history, today):
        return True, True, CLIPS, STANDALONE          # also the late make-up of a missed first slot
    if now.hour < SECOND_SLOT_HOUR:
        return False, False, 0, 0
    need = DAY_STANDALONE - _today(shorts_history, today)
    if need <= 0:
        return False, False, 0, 0
    return True, False, 0, min(need, STANDALONE)


def _load(path: str) -> list:
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main() -> int:
    go, longform, shorts, standalone = decide(_load(HISTORY), datetime.now(timezone.utc), _load(SHORTS_HISTORY))
    print(f"go={'true' if go else 'false'}")
    print(f"longform={'true' if longform else 'false'}")
    print(f"shorts={shorts}")
    print(f"standalone={standalone}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
