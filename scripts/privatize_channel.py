"""
Sets every public or unlisted video on the channel that was published before a
cutoff date to PRIVATE. Built to retire the old history channel (2026-12):
nothing is deleted, so any video can be made public again in YouTube Studio.

    python scripts/privatize_channel.py                    # dry run: list only
    python scripts/privatize_channel.py --apply            # make them private
    python scripts/privatize_channel.py --before 2026-12-15

Writes what it changed (id, title, old privacy) to --log, so the change can be
undone exactly. Needs a token with youtube.force-ssl or youtube (videos.update);
an upload-only token is refused before anything is changed.
Quota: about 1 unit per 50 videos listed, 50 units per video changed.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from googleapiclient.discovery import build  # noqa: E402

from agent import upload  # noqa: E402

# status fields videos.update accepts; everything else in `status` is read-only
WRITABLE = ("privacyStatus", "embeddable", "license", "publicStatsViewable",
            "selfDeclaredMadeForKids", "containsSyntheticMedia")


def channel_videos(youtube):
    me = youtube.channels().list(part="contentDetails,snippet", mine=True).execute()
    items = me.get("items") or []
    if not items:
        raise SystemExit("No channel for this token.")
    print(f"Channel: {items[0]['snippet']['title']}")
    uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        resp = youtube.playlistItems().list(
            part="contentDetails", playlistId=uploads, maxResults=50,
            pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in resp.get("items", [])]
        page = resp.get("nextPageToken")
        if not page:
            break
    videos = []
    for i in range(0, len(ids), 50):
        resp = youtube.videos().list(part="snippet,status",
                                     id=",".join(ids[i:i + 50])).execute()
        videos += resp.get("items", [])
    return videos


def to_change(videos, before):
    out = []
    for v in videos:
        published = v["snippet"].get("publishedAt", "")
        when = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else None
        if v["status"].get("privacyStatus") in ("public", "unlisted") and when and when < before:
            out.append(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="really change them")
    ap.add_argument("--before", default="2026-12-15",
                    help="only videos published before this UTC date")
    ap.add_argument("--log", default="workdir/privatized_videos.json")
    ap.add_argument("--max", type=int, default=190,
                    help="change at most this many (50 units each; the API allows 10,000 a day)")
    args = ap.parse_args()
    before = datetime.fromisoformat(args.before).replace(tzinfo=timezone.utc)

    scope = upload.READ_SCOPE
    if args.apply:
        scope, why = upload.delete_capable_scope()
        if not scope:
            raise SystemExit(f"Cannot change privacy: {why}")
    youtube = build("youtube", "v3", credentials=upload._credentials([scope]))

    videos = channel_videos(youtube)
    targets = to_change(videos, before)
    print(f"{len(videos)} videos on the channel; {len(targets)} public/unlisted "
          f"published before {args.before}:")
    for v in targets:
        print(f"  {v['id']}  {v['status']['privacyStatus']:8}  "
              f"{v['snippet']['publishedAt'][:10]}  {v['snippet']['title']}")
    if not args.apply:
        print("Dry run: nothing changed. Re-run with --apply.")
        return

    done, failed = [], []
    if len(targets) > args.max:
        print(f"Changing the newest {args.max} now; run again after the daily quota resets "
              "(midnight Pacific) for the rest.")
    for v in targets[:args.max]:
        status = {k: v["status"][k] for k in WRITABLE if k in v["status"]}
        old = status["privacyStatus"]
        status["privacyStatus"] = "private"
        try:
            youtube.videos().update(part="status",
                                    body={"id": v["id"], "status": status}).execute()
            done.append({"id": v["id"], "title": v["snippet"]["title"], "was": old})
        except Exception as e:  # noqa: BLE001 - report and carry on
            failed.append({"id": v["id"], "error": str(e)[:200]})
            print(f"  FAILED {v['id']}: {str(e)[:200]}")
            if "quotaExceeded" in str(e) or "quota" in str(e).lower():
                print("Daily quota used up; run again tomorrow for the rest.")
                break
    os.makedirs(os.path.dirname(args.log) or ".", exist_ok=True)
    with open(args.log, "w") as f:
        json.dump({"changed": done, "failed": failed}, f, indent=2)
    print(f"Made {len(done)} private, {len(failed)} failed, "
          f"{len(targets) - len(done) - len(failed)} left for the next run. Log: {args.log}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
