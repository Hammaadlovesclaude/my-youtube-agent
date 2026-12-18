"""
Long-form pipeline entry point:

  research -> voice -> media -> render (video + Shorts + thumbnail) -> upload -> record

    python -m agent.longform.main                  # full run
    python -m agent.longform.main --no-upload      # render only (files in workdir/longform)
    python -m agent.longform.main --script s.json  # skip research, use a written script

Uploads go out with PRIVACY_STATUS (private unless the repo variable says
otherwise). Its Shorts cover the same story but are written as Shorts of their
own (hook, the key facts, a closing question) rather than sliced out of a
chapter, which started mid-story; they are uploaded after it.
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone

from .. import config, quota
from . import focus, media, render, research, voice

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
HISTORY_PATH = os.path.join(ROOT, "content", "longform_history.json")
RECORD_DIR = os.path.join(ROOT, "data", "longform")
WORKDIR = os.path.join(config.WORKDIR, "longform")
THUMBNAIL_UNITS = 50


def load_history() -> list[dict]:
    try:
        with open(HISTORY_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(entries: list[dict]) -> None:
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, "w") as f:
        json.dump(entries, f, indent=2)


def _upload(path: str, title: str, desc: str, tags: list[str], thumb: str = None) -> str:
    from googleapiclient.http import MediaFileUpload
    from .. import upload
    script = {"metadata": {"category": "Science & Technology"}}
    video_id = upload.upload_video(path, title, desc, tags=tags, script=script,
                                   park_on_failure=False)
    if thumb:
        try:
            upload._get_service().thumbnails().set(
                videoId=video_id, media_body=MediaFileUpload(thumb, mimetype="image/jpeg")).execute()
            quota.record_units(THUMBNAIL_UNITS)
        except Exception as e:  # noqa: BLE001 - a missing thumbnail must not lose the video
            print(f"[longform] thumbnail not set (is the channel phone-verified?): {e}")
    return video_id


def _tags(script: dict) -> list[str]:
    tags, total = [], 0
    for t in [script.get("product", ""), script.get("brand", "")] + list(script.get("tags", [])):
        t = str(t).strip().replace("<", "").replace(">", "")
        if t and t.lower() not in {x.lower() for x in tags} and total + len(t) < 450:
            tags.append(t[:100])
            total += len(t) + 1
    return tags


def _clip_angles(script: dict, count: int) -> list[tuple[int, str]]:
    """(chapter, angle) for each Short: the chapters with the strongest single fact, each angle written from it."""
    out = []
    for i in render.pick_short_chapters(script, count=count):
        ch = script["chapters"][i]
        lead = " ".join(s for _, s in research.match.sentences(ch["narration"])[:3]).strip()
        angle = (ch.get("short_title") or ch.get("title") or "").strip()
        out.append((i, f"{angle}. {lead}" if angle else lead))
    return out


def _clip_shorts(script: dict, articles, video: dict, args) -> list[dict]:
    """Shorts about this video's story, each written and rendered as a complete Short of its own."""
    from . import shorts as shortsmod   # shorts.py imports this module
    made = []
    story = {"product": script.get("product", ""), "brand": script.get("brand", "")}
    for i, angle in _clip_angles(script, args.shorts):
        work = os.path.join(WORKDIR, f"clip_{i}")
        try:
            if not articles:
                raise RuntimeError("no fetched articles to write from")
            s = shortsmod.write_script({**story, "angle": angle}, articles)
            out = shortsmod.produce(s, work, slot=len(made) + 1)
            made.append({**out, "chapter": i, "script": s})
            print(f"      Short {i}: {s['title']!r} ({out['duration']:.0f}s)")
        except Exception as e:  # noqa: BLE001 - one Short must not cost the video or the others
            if args.no_upload:   # sample/offline runs: show the old chapter cut so the render still gets checked
                before = len(render.MUSIC_USED)
                out = render.render_short(script, i, WORKDIR, os.path.join(WORKDIR, f"short_{i}.mp4"),
                                          look=video.get("look"))
                made.append({**out, "music": render.MUSIC_USED[before:]})
            print(f"::warning::Short from chapter {i} not made as its own Short: {e}")
    return made


def run(args) -> dict:
    shutil.rmtree(WORKDIR, ignore_errors=True)
    os.makedirs(WORKDIR, exist_ok=True)
    history = load_history()

    if args.script:
        with open(args.script) as f:
            script = json.load(f)
    else:
        print("[1/5] Researching today's story...")
        script = research.research([h["product"] for h in history],
                                   focus_on=focus.longform_wants_focus(history))
    articles = script.pop("_articles", None) if isinstance(script, dict) else None
    with open(os.path.join(WORKDIR, "script.json"), "w") as f:
        json.dump(script, f, indent=2)
    print(f"      {script['title']}")

    print("[2/5] Narrating...")
    engine = voice.narrate(script["chapters"], WORKDIR)
    print(f"      {engine}  total {sum(c['duration'] for c in script['chapters']) / 60:.1f} min")

    print("[3/5] Fetching product images, concept renders and b-roll...")
    credits = media.resolve(script, WORKDIR)

    print("[4/5] Rendering...")
    render.MUSIC_USED.clear()
    video = render.render_longform(script, WORKDIR, os.path.join(WORKDIR, "longform.mp4"))
    thumb = render.thumbnail(script, os.path.join(WORKDIR, "thumbnail.jpg"))
    desc = render.description(script, video["chapters"], credits)
    shorts = _clip_shorts(script, articles, video, args)
    with open(os.path.join(WORKDIR, "description.txt"), "w") as f:
        f.write(desc)
    print(f"      long-form {video['duration'] / 60:.1f} min, {len(shorts)} Shorts, thumbnail ready")

    record = {
        "rendered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "product": script.get("product"), "title": script["title"],
        "duration_seconds": round(video["duration"], 1), "voice": engine,
        "sources": script.get("sources", []), "credits": credits,
        "chapters": [{"title": c["title"], "narration": c["narration"], "claims": c.get("claims", [])}
                     for c in script["chapters"]],
        "shorts": [],
    }
    if args.no_upload:
        print(f"[5/5] Upload skipped. Files are in {WORKDIR}")
        return record

    print("[5/5] Uploading...")
    tags = _tags(script)
    record["video_id"] = _upload(video["path"], script["title"][:100], desc, tags, thumb)
    print(f"      https://youtube.com/watch?v={record['video_id']}")
    for s in shorts:
        if s.get("script"):
            title = f"{s['script']['title'].strip()[:88]} #shorts"
            from .shorts import short_description
            sdesc = (f"Full video: https://youtube.com/watch?v={record['video_id']}\n\n"
                     + short_description(s["script"], s["credits"], s["music"]))
            stags = _tags(s["script"])
        else:
            ch = script["chapters"][s["chapter"]]
            hook = (ch.get("short_title") or "").strip() or f"{ch['title']} | {script.get('product', '')}"
            title = f"{hook[:88]} #shorts"
            sdesc = (f"{ch['narration'][:300]}...\n\nFull video: https://youtube.com/watch?v="
                     f"{record['video_id']}\n\n" + (render.music_credit(s["music"]) or "") +
                     f"\n\n#{script.get('brand', 'tech').replace(' ', '')} #tech #shorts")
            stags = tags
        try:
            sid = _upload(s["path"], title, sdesc, stags)
            record["shorts"].append({"video_id": sid, "chapter": s["chapter"], "title": title})
            print(f"      Short: https://youtube.com/shorts/{sid}")
        except Exception as e:  # noqa: BLE001 - the long-form is already live
            print(f"[longform] Short {s['chapter']} failed to upload: {e}")

    month = datetime.now(timezone.utc).strftime("%Y-%m")
    os.makedirs(os.path.join(RECORD_DIR, month), exist_ok=True)
    with open(os.path.join(RECORD_DIR, month, f"{record['video_id']}.json"), "w") as f:
        json.dump(record, f, indent=2)
    history.append({"product": script.get("product"), "title": script["title"],
                    "video_id": record["video_id"], "date": record["rendered_at"][:10]})
    save_history(history)
    # The workflow makes one extra standalone Short (a new story) for every clip Short that did not go up.
    with open(os.path.join(WORKDIR, "clips_missing"), "w") as f:
        f.write(str(max(0, args.shorts - len(record["shorts"]))))
    return record


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--script", help="use this script JSON instead of researching")
    p.add_argument("--no-upload", action="store_true")
    p.add_argument("--shorts", type=int, default=int(os.getenv("LONGFORM_SHORTS", "3")))
    args = p.parse_args(argv)
    run(args)


if __name__ == "__main__":
    sys.exit(main())
