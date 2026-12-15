"""
Standalone Shorts: their own stories, not clips of the long-form video.

Each day, after the long-form video, this picks N OTHER fresh tech stories
(never the long-form's product, never one covered in the last few weeks),
writes a 35-55 second vertical script for each with the same exact-model
visual rules, and renders and uploads it.

    python -m agent.longform.shorts                 # 2 Shorts, uploaded
    python -m agent.longform.shorts --count 1 --no-upload
    python -m agent.longform.shorts --script s.json --no-upload

Free-API cost per Short: 1-2 Gemini text calls (one pick call is shared by
all of today's Shorts) plus 1 vision call; voice is Kokoro on the runner.
"""
import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone

from .. import config
from . import match, media, news, render, research, voice
from .motion import data as mdata
from .main import ROOT, _tags, _upload, load_history

HISTORY_PATH = os.path.join(ROOT, "content", "shorts_history.json")
RECORD_DIR = os.path.join(ROOT, "data", "shorts")
WORKDIR = os.path.join(config.WORKDIR, "shorts")
WORDS = (90, 150)          # ~35-55 s at the narrator's pace
AVOID_DAYS = 21
SHORT_GRAPHICS = ("price", "versus", "gauge", "countdown", "quote", "meter", "list", "before_after", "keyword",
                  "numbers", "share", "score", "tiers", "proscons", "timeline")

PICK_PROMPT = """Fresh headlines (index | outlet | date | title | summary):

{headlines}

Do NOT pick any of these products (already covered): {avoid}

Pick the {count} best DIFFERENT stories for 45-second YouTube Shorts, each
about ONE specific product (e.g. "Pixel 11 Pro", "Nintendo Switch 2 Lite").
A great Short has ONE surprising fact a viewer can grasp in 3 seconds: a
leaked design, a price, a release date, a shocking spec, a cancelled product.
Prefer big brands and stories several outlets are covering. Skip podcasts,
deals, how-tos, opinion and app updates. The {count} products must all differ.

Return JSON:
{{"stories": [{{"product": "exact product name", "brand": "manufacturer",
  "angle": "the one surprising fact this Short is about",
  "article_indices": [indices of every headline about it],
  "search_terms": ["2-4 short phrases that would appear in other headlines about it"]}}]}}"""

WRITE_PROMPT = """Product: {product} ({brand})
The one surprising fact: {angle}

Write a YouTube Short: {low}-{high} spoken words (about 35-55 seconds).
- Sentence one is the hook, 12 words or fewer, and states or teases the
  surprising fact immediately ("Samsung just killed the S27 Edge."). Never
  open with "Hey guys", "In this video", "Did you know" or a greeting.
- Then the 2-4 most interesting details, attributed to their source.
- End with a one-line question for the comments.
- Vertical video: keep sentences short and visual.

Source articles:
{articles}

Real images from those articles (id: what the image shows):
{images}

Return JSON exactly in this shape:
{{
 "title": "Short title <= 60 chars, curiosity + product name, no hashtags",
 "description": "1-2 sentences",
 "tags": ["5-10 search tags"],
 "chapters": [{{
   "title": "2-4 word on-screen label",
   "narration": "everything the narrator says",
   "claims": [{{"text": "one factual claim", "status": "confirmed|reported|rumor",
               "source": "outlet or person", "url": "one of the article URLs"}}],
   "visuals": [
     {{"kind": "product", "product": "exact model shown", "image": 0, "say": "exact words from the narration"}},
     {{"kind": "concept", "product": "exact rumored model", "image": 3, "prompt": "photoreal render prompt", "say": "..."}},
     {{"kind": "stat", "value": "$399", "label": "rumored starting price"}}
   ]}}]
}}
Exactly ONE chapter. 4-8 visuals, mostly real images of the exact model being
talked about; one or two graphics at most (a stat, or one of the kinds below); no tables.
Graphics for a Short (vertical screen, keep them tiny: 2-4 items, short labels, numbers from the articles only):
{{"kind": "price", "label": "Pixel 11 Pro", "value": "$999", "old": "$1,099"}}
{{"kind": "versus", "names": ["A20 Pro", "Snapdragon 9 Gen 6"], "items": [{{"label": "Single-core", "a": "3,920", "b": "3,410"}}]}}
{{"kind": "gauge", "label": "Peak brightness", "value": "2,600", "max": "3,000", "unit": "nits"}}
{{"kind": "countdown", "label": "On sale", "date": "2026-09-11"}}
{{"kind": "quote", "text": "exact words", "source": "Mark Gurman", "role": "Bloomberg"}}
{{"kind": "meter", "claim": "short claim", "status": "rumor", "source": "Ice Universe"}}
{{"kind": "list", "title": "What is new", "items": ["Titanium frame", "120 Hz display"]}}
{{"kind": "before_after", "title": "Battery", "before": {{"label": "Last year", "value": "24 h"}}, "after": {{"label": "This year", "value": "36 h"}}}}
{{"kind": "keyword", "text": "Thinner", "sub": "7.9 mm"}}

Visual rules (hard) - viewers must always SEE what they HEAR:
- Every product/concept visual has "say": 3-10 words copied exactly from the
  narration; it appears when those words are spoken.
- "product"/"concept" name ONE exact model that the narration names; never
  "Samsung phone" or "smartphone".
- "image": the id of a real image (or VIDEO CLIP) above that shows THAT exact
  model; leave it out if none fits."""


def load_shorts_history() -> list[dict]:
    try:
        with open(HISTORY_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def recent_products(days: int = AVOID_DAYS) -> list[str]:
    """Products the long-form videos and the Shorts covered recently."""
    today = datetime.now(timezone.utc).date()
    out = []
    for h in load_history() + load_shorts_history():
        try:
            age = (today - datetime.fromisoformat(h.get("date", "")[:10]).date()).days
        except ValueError:
            age = 0
        if age <= days and h.get("product"):
            out.append(h["product"])
    return out


def _covered(product: str, avoid: list[str]) -> bool:
    return any(match.matches(product, a) or match.matches(a, product) or
               product.strip().lower() == a.strip().lower() for a in avoid)


def pick_stories(headlines: list[dict], avoid: list[str], count: int) -> list[dict]:
    if not headlines:
        raise RuntimeError("No tech headlines could be fetched from any feed.")
    pool = headlines[:150]
    reply = research.llm.generate(
        PICK_PROMPT.format(headlines=research._headline_table(pool),
                           avoid=", ".join(avoid[-60:]) or "none", count=count + 1),
        system=research.PICK_SYSTEM, want_json=True, temperature=0.5)
    stories = reply.get("stories") if isinstance(reply, dict) else reply
    picked, seen = [], list(avoid)
    for s in stories if isinstance(stories, list) else []:
        if not isinstance(s, dict) or not s.get("product") or _covered(s["product"], seen):
            continue
        arts = [pool[i] for i in s.get("article_indices", []) if isinstance(i, int) and 0 <= i < len(pool)]
        terms = [t.lower() for t in s.get("search_terms", []) if isinstance(t, str) and t.strip()]
        terms.append(s["product"].lower())
        arts += [h for h in headlines if h not in arts and any(t in h["title"].lower() for t in terms)]
        if arts:
            picked.append({**s, "articles": arts[:5]})
            seen.append(s["product"])
    return picked[:count]


def validate(script: dict, allowed_urls: set[str], images: list[dict]) -> list[str]:
    if not isinstance(script, dict):
        return ["script is not a JSON object"]
    problems = []
    if not isinstance(script.get("title"), str) or not 10 <= len(script["title"]) <= 70:
        problems.append("title must be 10-70 characters")
    chapters = script.get("chapters")
    if not isinstance(chapters, list) or len(chapters) != 1 or not isinstance(chapters[0], dict):
        return problems + ["exactly one chapter is required"]
    ch = chapters[0]
    narration = ch.get("narration", "")
    if not isinstance(narration, str):
        return problems + ["narration is missing"]
    words = len(narration.split())
    if not WORDS[0] <= words <= WORDS[1]:
        problems.append(f"narration is {words} words; needs {WORDS[0]}-{WORDS[1]}")
    first = (match.sentences(narration) or [(0, "")])[0][1]
    if len(first.split()) > 16:  # the prompt asks for 12; small models overshoot
        problems.append(f"the hook (first sentence) is {len(first.split())} words; keep it to 12 or fewer")
    if re.match(r"\s*(hey|hi|hello|welcome|in this video|did you know|so,? )", narration, re.I):
        problems.append("open with the surprising fact, not a greeting or 'did you know'")
    if re.search(r"[*#\[\]]|\(pause\)|\bnarrator\b", narration, re.I):
        problems.append("narration contains markup or stage directions")
    for c in ch.get("claims") or []:
        if not isinstance(c, dict) or c.get("url") not in allowed_urls:
            problems.append(f"claim cites {c.get('url') if isinstance(c, dict) else c!r}, "
                            "which is not a provided article URL")
        elif c.get("status") not in research.STATUSES:
            problems.append(f"claim status {c.get('status')!r} is not one of {research.STATUSES}")
    visuals = ch.get("visuals")
    if not isinstance(visuals, list) or not 3 <= len(visuals) <= 10:
        return problems + ["the chapter needs 4-8 visuals"]
    pictures = 0
    for v in visuals:
        kind = v.get("kind") if isinstance(v, dict) else None
        if kind not in ("product", "concept", "stat", "stock") + SHORT_GRAPHICS:
            problems.append(f"visual kind {kind!r} is not allowed in a Short")
            continue
        if kind == "stat" and not str(v.get("value", "")).strip():
            problems.append("stat has no value")
        if kind in SHORT_GRAPHICS and mdata.normalize(kind, v) is None:
            problems.append(f"{kind} graphic is missing required fields; fix it or use another visual")
            continue
        if kind == "concept" and not str(v.get("prompt", "")).strip() and v.get("image") is None:
            problems.append("concept visual needs an image id or a prompt")
        pictures += kind in ("product", "concept")
        if kind in SHORT_GRAPHICS:
            continue
        problems += research._check_visual(v, narration, images, "the Short")
    if pictures < 2:
        problems.append("a Short needs at least 2 product/concept visuals")
    return problems


def write_script(story: dict, articles: list[dict]) -> dict:
    allowed = {a["url"] for a in articles}
    images = research.vet_images(research.collect_images(articles, limit=20))
    prompt = WRITE_PROMPT.format(product=story["product"], brand=story.get("brand", ""),
                                 angle=story.get("angle", ""), low=WORDS[0] + 10, high=WORDS[1] - 15,
                                 articles=research._article_block(articles),
                                 images=research._image_block(images))
    script, problems = None, []
    for attempt in range(3):
        ask = prompt if not problems else (
            prompt + "\n\nYour previous answer was rejected for these problems; fix ALL of them:\n- "
            + "\n- ".join(problems[:15]) + "\n\nPrevious answer:\n" + json.dumps(script)[:8000])
        script = research.llm.generate(ask, system=research.WRITE_SYSTEM, want_json=True, temperature=0.8)
        problems = validate(research.repair(script, images), allowed, images)
        if not problems:
            break
        print(f"[shorts] attempt {attempt + 1} rejected: {problems[:4]}")
    if problems:
        raise RuntimeError("Short failed validation:\n  " + "\n  ".join(problems[:10]))
    script.update(product=story["product"], brand=story.get("brand", ""), images=images,
                  sources=[{"name": a.get("source", ""), "title": a.get("title", ""), "url": a["url"]}
                           for a in articles],
                  official_links=sorted({l for a in articles for l in a.get("official_links", [])}))
    return script


def research_shorts(count: int, avoid: list[str]) -> list[dict]:
    headlines = news.recent_headlines()
    scripts = []
    for story in pick_stories(headlines, avoid, count):
        try:
            articles = news.fetch_sources([a["url"] for a in story["articles"]])
            by_url = {a["url"]: a for a in story["articles"]}
            for art in articles:
                art["source"] = by_url.get(art["url"], {}).get("source", "")
            if articles:
                print(f"[shorts] writing {story['product']!r}: {story.get('angle', '')}")
                scripts.append(write_script(story, articles))
        except Exception as e:  # noqa: BLE001 - one bad story must not cost the others
            print(f"[shorts] skipped {story.get('product')!r}: {e}")
    return scripts


def produce(script: dict, workdir: str, slot: int = 1) -> dict:
    """Voice, pictures and the vertical render for one standalone Short."""
    os.makedirs(workdir, exist_ok=True)
    voice.narrate(script["chapters"], workdir)
    credits = media.resolve(script, workdir)
    before = len(render.MUSIC_USED)
    out = render.render_short(script, 0, workdir, os.path.join(workdir, "short.mp4"),
                              look=render.video_look(script, slot=slot))
    return {**out, "credits": credits, "music": render.MUSIC_USED[before:]}


def short_description(script: dict, credits: list, music: list[str] = None) -> str:
    ch = script["chapters"][0]
    lines = [script.get("description", "").strip(), "", "Sources:"]
    lines += [f"- {s['name'] or s['title']}: {s['url']}" for s in script.get("sources", [])[:4]]
    brand = re.sub(r"\W", "", script.get("brand", "") or "tech")
    product = re.sub(r"\W", "", script.get("product", ""))
    credit = render.music_credit(music or [])
    if credit:
        lines += ["", credit]
    lines += ["", f"#{brand} #{product} #tech #shorts"]
    if any(c.get("kind") == "concept" for c in credits if isinstance(c, dict)) or \
            any(v.get("kind") == "concept" for v in ch["visuals"]):
        lines.insert(1, "Concept images are renders, not official photos.")
    return "\n".join(l for l in lines if l is not None)


def run(args) -> list[dict]:
    shutil.rmtree(WORKDIR, ignore_errors=True)
    os.makedirs(WORKDIR, exist_ok=True)
    if args.script:
        with open(args.script) as f:
            loaded = json.load(f)
        scripts = loaded if isinstance(loaded, list) else [loaded]
    else:
        scripts = research_shorts(args.count, recent_products())
    if not scripts:
        raise SystemExit("[shorts] no Short could be written today")
    history, records = load_shorts_history(), []
    for n, script in enumerate(scripts):
        work = os.path.join(WORKDIR, str(n))
        try:
            out = produce(script, work, slot=n + 1)
        except Exception as e:  # noqa: BLE001
            print(f"[shorts] {script.get('product')!r} failed to render: {e}")
            continue
        record = {"product": script.get("product"), "title": script["title"],
                  "date": datetime.now(timezone.utc).date().isoformat(),
                  "duration_seconds": round(out["duration"], 1), "path": out["path"]}
        print(f"[shorts] rendered {record['title']!r} ({out['duration']:.0f}s)")
        if not args.no_upload:
            title = f"{script['title'].strip()[:88]} #shorts"
            try:
                record["video_id"] = _upload(out["path"], title, short_description(script, out["credits"], out["music"]),
                                             _tags(script))
                print(f"      https://youtube.com/shorts/{record['video_id']}")
            except Exception as e:  # noqa: BLE001
                print(f"[shorts] upload failed: {e}")
                continue
            history.append({k: record[k] for k in ("product", "title", "date", "video_id")})
            month = record["date"][:7]
            os.makedirs(os.path.join(RECORD_DIR, month), exist_ok=True)
            with open(os.path.join(RECORD_DIR, month, f"{record['video_id']}.json"), "w") as f:
                json.dump({**record, "sources": script.get("sources", []),
                           "narration": script["chapters"][0]["narration"],
                           "claims": script["chapters"][0].get("claims", [])}, f, indent=2)
        records.append(record)
    if not args.no_upload:
        os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
        with open(HISTORY_PATH, "w") as f:
            json.dump(history, f, indent=2)
    return records


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=int(os.getenv("STANDALONE_SHORTS", "2")))
    p.add_argument("--script", help="a Short script JSON (or a list of them) instead of research")
    p.add_argument("--no-upload", action="store_true")
    run(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
