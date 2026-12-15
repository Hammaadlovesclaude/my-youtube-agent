"""
Researches and writes one long-form tech video, using a free model
(agent/llm.py) over articles news.py really fetched.

Two calls:
  1. pick   - choose today's product story from fresh headlines
  2. write  - turn the fetched articles into a chaptered, attributed script

Every claim in the script carries a status (confirmed / reported / rumor), the
outlet that said it, and the URL it came from. validate() rejects a script
whose URLs were not in the fetched set, so the model cannot invent a source.
"""
import json
import os
import re

from .. import llm
from . import match, news, vision
from .motion import data as mdata

STATUSES = ("confirmed", "reported", "rumor")
# Data graphics drawn by the motion engine (agent/longform/motion): each is plain JSON the script fills in.
DATA_KINDS = ("versus", "ranking", "bars", "line", "share", "gauge", "score", "sizes", "timeline", "price", "tiers",
              "proscons", "list", "numbers", "specs", "matrix", "before_after", "quote", "source", "countdown",
              "meter", "regions", "keyword")
PHOTO_GRAPHICS = ("callouts",)   # a graphic laid over a real product photo
VISUAL_KINDS = ("product", "concept", "table", "stat", "stock") + DATA_KINDS + PHOTO_GRAPHICS
MEDIA_KINDS = ("product", "concept", "stock")
WORDS_PER_MINUTE = 155


def target_minutes() -> float:
    try:
        return max(3.0, float(os.getenv("LONGFORM_MINUTES", "5")))
    except ValueError:
        return 5.0


def word_range(minutes: float = None) -> tuple[int, int]:
    words = (minutes or target_minutes()) * WORDS_PER_MINUTE
    return int(words * 0.8), int(words * 1.3)


PICK_SYSTEM = """You are the producer of a tech YouTube channel that covers
upcoming and newly launched consumer products: phones, Macs, PCs, tablets,
cameras, wearables, consoles. Leaks and rumors are welcome, as long as they
come from a named outlet or analyst. You pick ONE story per day that people
are actively searching for."""

PICK_PROMPT = """Fresh headlines (index | outlet | date | title | summary):

{headlines}

Products already covered recently (do NOT pick these again unless there is
major new information): {avoid}

Pick the single best story for a {minutes:.0f}-minute video about ONE specific
product (e.g. "iPhone 18 Pro", "Mac mini M5", "Fujifilm X-T6"). Prefer stories
several outlets are covering, big-brand products, prices, release dates,
redesigns and leaks. Skip podcasts, deals, how-tos, opinion and app updates.

Return JSON:
{{"product": "exact product name",
  "brand": "manufacturer",
  "angle": "one sentence: what this video is about",
  "article_indices": [indices of every headline relevant to this product],
  "search_terms": ["2-4 short phrases that would appear in other headlines about it"]}}"""

WRITE_SYSTEM = """You write scripts for a popular faceless tech YouTube channel.
Style: energetic, confident, conversational, like a top tech YouTuber talking
to a friend. Short punchy sentences. Hooks and open loops. Never robotic,
never "In this video we will". No emojis, no stage directions, no markdown in
narration. Spell numbers the way a narrator says them when that reads better.

Truthfulness rules (hard):
- Use ONLY facts found in the provided articles. Never invent specs, prices,
  dates or quotes.
- Attribute every non-official claim in the narration itself:
  "according to Bloomberg's Mark Gurman", "MacRumors reports", "leaker X claims".
- status: "confirmed" = the manufacturer announced it; "reported" = a named
  outlet or analyst with a track record; "rumor" = unverified leaker, supply
  chain whispers, or anything speculative.
- If something is speculation on your part, say so ("my guess is").
- Every claim's "url" must be one of the article URLs given to you, exactly."""

WRITE_PROMPT = """Product: {product} ({brand})
Angle: {angle}
Target length: about {words} spoken words ({minutes:.0f} minutes), split into
{chapters_min}-{chapters_max} chapters. The first chapter is a 12-25 second
cold-open hook that teases the most surprising detail; the last chapter is a
verdict ("should you wait / buy") with a question for the comments.

Source articles:
{articles}

Real images from those articles (id: what the image shows):
{images}

Return JSON exactly in this shape:
{{
 "title": "YouTube title, <= 90 chars, curiosity + product name, e.g. 'iPhone 18 Pro LEAKS - Apple's Biggest Camera Change Yet?'",
 "description": "2-3 sentence YouTube description (no timestamps, no links)",
 "tags": ["8-15 search tags"],
 "thumbnail_text": "2-4 WORD thumbnail text, all caps",
 "hero_query": "Wikimedia Commons search for the closest REAL existing product photo, e.g. 'iPhone 16 Pro'",
 "concept_prompt": "photoreal studio product render prompt for the rumored product, describing leaked design details, no text, no logos",
 "chapters": [
  {{
   "title": "short chapter title (<= 32 chars)",
   "short_title": "if this chapter works alone as a YouTube Short: a hook title <= 60 chars naming the product, e.g. 'Galaxy S27 Ultra fixes Samsung's worst screen feature?'",
   "narration": "what the narrator says in this chapter",
   "claims": [{{"text": "one factual claim made in this chapter", "status": "confirmed|reported|rumor",
               "source": "outlet or person", "url": "one of the article URLs"}}],
   "visuals": [
     {{"kind": "product", "product": "exact model shown, e.g. 'Samsung Galaxy S26 Ultra'", "image": 0,
       "say": "exact words from this chapter's narration during which it appears"}},
     {{"kind": "concept", "product": "exact rumored model, e.g. 'Samsung Galaxy S27 Ultra'", "image": 3,
       "prompt": "photoreal render prompt of the rumored product, from the leaked details", "say": "..."}},
     {{"kind": "table", "title": "table title", "columns": ["Spec", "Old model", "Rumored"],
       "rows": [["Chip", "M4", "M5"], ["Price", "$599", "$399"]]}},
     {{"kind": "stat", "value": "$399", "label": "rumored starting price", "context": "optional short note"}},
     {{"kind": "stock", "query": "generic b-roll, e.g. 'person typing on laptop'", "say": "..."}}
   ]
  }}
 ]
}}
More graphics you may use instead of a table or stat, when the articles give the numbers or facts (all fields simple;
numbers as the text you would show on screen, e.g. "3,920", "$999", "36 h"; every graphic may carry an optional "say"):
{graphics}
Each chapter needs 3-6 visuals in the order they should appear. The video is
mostly real pictures of the products: every time the narration moves to a
different product, add a product/concept visual for it (the editor then cuts
between many photos of that product every few seconds). Use one or two tables
in the whole video (spec comparisons, price tiers) and a few stats; stats are
small badges over the footage. Fill tables and stats ONLY with numbers from
the articles.

Graphic rules: pick the graphic that fits the fact (a price drop is "price", two chips compared is "versus", a
release date is "countdown"). Use 2-4 different graphic kinds per video, never the same kind back to back, only
facts from the articles, and keep every label short. Skip a graphic rather than invent a number.

Visual rules (hard) - viewers must always SEE what they HEAR:
- Every visual has "say": 3-10 words copied exactly from that chapter's
  narration. It appears on screen when those words are spoken.
- "product"/"concept" name ONE exact model ("Samsung Galaxy S26 Ultra", never
  "Samsung phone" or "smartphone display"), and that model must be named in
  this chapter's (or the previous chapter's) narration. Last year's model? Show last year's
  model (kind "product"). Talking about the rumored one? Show the rumored one
  (kind "concept": a leaked image/CAD or a labelled concept render).
- "image": the id of a real image (or VIDEO CLIP) above that shows THAT exact model. Prefer
  these real images over everything else. Leave "image" out if none fits;
  never pick an image of a different model.
- "stock" only while the narration is generic (people, offices, factories),
  never when a product is named."""


GRAPHICS_DOC = """ {"kind": "versus", "names": ["A20 Pro", "Snapdragon 9 Gen 6"], "items": [{"label": "Single-core", "a": "3,920", "b": "3,410", "better": "higher"}]}   (2-5 items)
 {"kind": "ranking", "title": "Fastest charging", "unit": "W", "items": [{"name": "OnePlus 15", "value": "120"}, ...]}   (3-8 items)
 {"kind": "bars", "title": "Battery life", "unit": "hours", "points": [{"label": "S26", "value": "31"}, ...]}   (2-8 bars)
 {"kind": "line", "title": "Sales", "unit": "million", "points": [{"label": "Q1", "value": "6.2"}, ...]}   (3-10 points over time)
 {"kind": "share", "title": "Market share", "items": [{"label": "Apple", "value": "19"}, ...]}   (2-6 parts)
 {"kind": "gauge", "label": "Peak brightness", "value": "2,600", "max": "3,000", "unit": "nits"}
 {"kind": "score", "title": "Verdict", "value": "8.6", "max": "10", "breakdown": [{"label": "Camera", "value": "9.2"}]}
 {"kind": "sizes", "title": "Screen sizes", "unit": "mm", "items": [{"label": "S27 Ultra", "w": 78.1, "h": 163.4}, ...]}   (2-4, drawn to scale)
 {"kind": "timeline", "title": "Release path", "events": [{"when": "Aug 12", "what": "Invites go out"}, ...]}   (2-6)
 {"kind": "price", "label": "Pixel 11 Pro, 256 GB", "value": "$999", "old": "$1,099"}   ("old" optional: shows the change)
 {"kind": "tiers", "title": "Storage", "items": [{"label": "128 GB", "price": "$799"}, ...]}   (2-4)
 {"kind": "proscons", "title": "Galaxy S27 Ultra", "pros": ["..."], "cons": ["..."]}   (1-5 each, under 8 words each)
 {"kind": "list", "title": "What is new", "items": ["Titanium frame", ...]}   (2-7 short items)
 {"kind": "numbers", "title": "By the numbers", "items": [{"value": "200 MP", "label": "main camera"}, ...]}   (3-6)
 {"kind": "specs", "product": "Galaxy S27 Ultra", "rows": [["Display", "6.9 in OLED"], ...]}   (2-8 rows)
 {"kind": "matrix", "title": "Features", "columns": ["Pixel 11", "S27 Ultra"], "rows": [["Satellite SOS", true, false]]}   (true/false or short text)
 {"kind": "before_after", "title": "Battery", "before": {"label": "Last year", "value": "24 h"}, "after": {"label": "This year", "value": "36 h"}}
 {"kind": "quote", "text": "exact words said by the source", "source": "Mark Gurman", "role": "Bloomberg"}
 {"kind": "source", "outlet": "Bloomberg", "headline": "headline as published", "date": "Dec 14"}
 {"kind": "countdown", "label": "Pixel 11 goes on sale", "date": "2026-09-11"}   (ISO date in the future)
 {"kind": "meter", "claim": "Samsung drops the S Pen slot", "status": "rumor", "source": "Ice Universe"}   (status as for claims)
 {"kind": "regions", "title": "Where it launches", "regions": [{"name": "United States", "status": "available|soon|no"}, ...]}
 {"kind": "keyword", "text": "Thinner", "sub": "7.9 mm, the slimmest iPhone ever"}   (one word of at most 24 characters)
 {"kind": "callouts", "product": "exact model shown", "image": 2, "say": "...", "callouts": [{"label": "Main camera", "value": "200 MP"}, ...]}   (2-5; labels over a real photo, same rules as "product")"""


def _headline_table(items: list[dict]) -> str:
    rows = []
    for n, i in enumerate(items):
        date = i["published"].strftime("%m-%d") if i.get("published") else "?"
        rows.append(f"{n} | {i['source']} | {date} | {i['title']} | {i['summary'][:160]}")
    return "\n".join(rows)


def pick_story(headlines: list[dict], avoid: list[str]) -> dict:
    if not headlines:
        raise RuntimeError("No tech headlines could be fetched from any feed.")
    pool = headlines[:150]
    choice = llm.generate(
        PICK_PROMPT.format(headlines=_headline_table(pool),
                           avoid=", ".join(avoid[-40:]) or "none",
                           minutes=target_minutes()),
        system=PICK_SYSTEM, want_json=True, temperature=0.4)
    if not isinstance(choice, dict) or not choice.get("product"):
        raise RuntimeError(f"Story pick returned no product: {str(choice)[:300]}")
    picked = [pool[i] for i in choice.get("article_indices", [])
              if isinstance(i, int) and 0 <= i < len(pool)]
    terms = [t.lower() for t in choice.get("search_terms", []) if isinstance(t, str) and t.strip()]
    terms.append(choice["product"].lower())
    for item in headlines:
        if item not in picked and any(t in item["title"].lower() for t in terms):
            picked.append(item)
    choice["articles"] = picked[:8]
    return choice


def _article_block(articles: list[dict]) -> str:
    return "\n\n".join(
        f"[{n}] URL: {a['url']}\nOutlet: {a.get('source', '')}\nTitle: {a.get('title', '')}\n{a['text'][:6000]}"
        for n, a in enumerate(articles))


def _image_block(images: list[dict]) -> str:
    if not images:
        return "(none found - leave \"image\" out)"
    return "\n".join(f"{n}: {'VIDEO CLIP ' if im.get('video') else ''}{im['alt'][:160]}"
                     + (f"  [looks like {im['seen']}]" if im.get("seen") else "")
                     for n, im in enumerate(images))


def _check_visual(v: dict, narration: str, images: list[dict], where: str,
                  previous: str = "") -> list[str]:
    """What's on screen must be what's being said (in this chapter, or the
    one before it when this chapter carries on with the same subject)."""
    problems = []
    kind = v["kind"]
    say = v.get("say")
    if kind in MEDIA_KINDS or kind in PHOTO_GRAPHICS or say:
        if not isinstance(say, str) or match.phrase_index(say, narration) < 0:
            problems.append(f"{where} {kind} visual: \"say\" {say!r} must be words copied exactly "
                            "from this chapter's narration")
    if kind in ("product", "concept") + PHOTO_GRAPHICS:
        name = str(v.get("product") or v.get("query") or "")
        if not match.has_model(name):
            problems.append(f"{where} {kind} visual must name one exact model with its number, "
                            f"not {name!r}")
        elif not (match.mentioned(name, narration) or match.mentioned(name, previous)):
            problems.append(f"{where} {kind} visual shows {name!r}, which this chapter's narration "
                            "never names; show what is being talked about")
        img = v.get("image")
        if img is not None:
            if not isinstance(img, int) or not 0 <= img < len(images):
                problems.append(f"{where} image {img!r} is not one of the image ids")
            elif match.has_model(name) and not match.matches(name, images[img]["alt"] + " " + images[img]["url"],
                                                          images[img].get("context", "")):
                problems.append(f"{where} image {img} shows {images[img]['alt'][:60]!r}, not {name!r}; "
                                "pick a matching image or leave \"image\" out")
    return problems


def repair(script: dict, images: list[dict]) -> dict:
    """Fixes, in place, the picture mistakes a small model keeps repeating
    instead of rejecting the whole script for them: a photo of the wrong
    model is dropped (the visual falls back to a search for the right one),
    and a product/concept visual for a model the narration never names is
    removed when the chapter has other visuals left."""
    if not isinstance(script, dict) or not isinstance(script.get("chapters"), list):
        return script
    chapters = script["chapters"]
    for n, ch in enumerate(chapters):
        if not isinstance(ch, dict) or not isinstance(ch.get("visuals"), list):
            continue
        narration = ch.get("narration") if isinstance(ch.get("narration"), str) else ""
        prev = chapters[n - 1].get("narration", "") if n and isinstance(chapters[n - 1], dict) else ""
        prev = prev if isinstance(prev, str) else ""
        kept = []
        for v in ch["visuals"]:
            if isinstance(v, dict) and v.get("kind") in DATA_KINDS + ("table", "stat"):
                clean = mdata.normalize(v["kind"], v)       # coerce, trim, clamp; drop what cannot be drawn
                if clean is None:
                    if len(ch["visuals"]) > 1 and v.get("kind") != "table":
                        continue
                else:
                    v.update({k: x for k, x in clean.items() if x is not None})
            if isinstance(v, dict) and v.get("kind") in ("product", "concept") + PHOTO_GRAPHICS:
                say = v.get("say")
                name = str(v.get("product") or v.get("query") or "")
                if name.strip() and not match.has_model(name):
                    if v["kind"] in PHOTO_GRAPHICS:
                        continue          # callouts need a photo of an exact model
                    # "ChatGPT Mac App" has no model number: search footage for it instead.
                    v.clear()
                    v.update({"kind": "stock", "query": name, **({"say": say} if say else {})})
                    kept.append(v)
                    continue
                img = v.get("image")
                if img is not None and (not isinstance(img, int) or not 0 <= img < len(images) or (
                        match.has_model(name) and not match.matches(
                            name, images[img]["alt"] + " " + images[img]["url"], images[img].get("context", "")))):
                    v.pop("image")
                    if v["kind"] == "concept" and not str(v.get("prompt", "")).strip():
                        v["prompt"] = name
                    if v["kind"] in PHOTO_GRAPHICS:
                        continue          # no photo of that exact model: no callouts graphic
                if (match.has_model(name) and narration
                        and not (match.mentioned(name, narration) or match.mentioned(name, prev))):
                    continue
            kept.append(v)
        if kept:
            ch["visuals"] = kept
    return script


def validate(script: dict, allowed_urls: set[str], minutes: float = None,
             images: list[dict] = None) -> list[str]:
    """Problems with a written script; empty means publishable."""
    problems = []
    images = images if images is not None else script.get("images") or []
    if not isinstance(script, dict):
        return ["script is not a JSON object"]
    title = script.get("title", "")
    if not isinstance(title, str) or not 10 <= len(title) <= 100:
        problems.append("title must be 10-100 characters")
    if not isinstance(script.get("description"), str) or not script["description"].strip():
        problems.append("description is missing")
    chapters = script.get("chapters")
    if not isinstance(chapters, list) or not 4 <= len(chapters) <= 12:
        return problems + ["chapters must be a list of 4-12 chapters"]
    total_words, tables, stats = 0, 0, 0
    for n, ch in enumerate(chapters):
        where = f"chapter {n} ({ch.get('title', '?')!r})" if isinstance(ch, dict) else f"chapter {n}"
        if not isinstance(ch, dict):
            problems.append(f"{where} is not an object")
            continue
        if not isinstance(ch.get("title"), str) or not ch["title"].strip():
            problems.append(f"{where} has no title")
        narration = ch.get("narration", "")
        if not isinstance(narration, str) or len(narration.split()) < 25:
            problems.append(f"{where} narration is under 25 words")
        else:
            total_words += len(narration.split())
            if re.search(r"[*#\[\]]|\(pause\)|\bnarrator\b", narration, re.I):
                problems.append(f"{where} narration contains markup or stage directions")
        for c in ch.get("claims") or []:
            if not isinstance(c, dict):
                problems.append(f"{where} has a non-object claim")
                continue
            if c.get("status") not in STATUSES:
                problems.append(f"{where} claim status {c.get('status')!r} is not one of {STATUSES}")
            if c.get("url") not in allowed_urls:
                problems.append(f"{where} claim cites {c.get('url')!r}, which is not a provided article URL")
            if not str(c.get("source", "")).strip():
                problems.append(f"{where} claim has no source name")
        visuals = ch.get("visuals")
        if not isinstance(visuals, list) or not visuals:
            problems.append(f"{where} has no visuals")
            continue
        for v in visuals:
            kind = v.get("kind") if isinstance(v, dict) else None
            if kind not in VISUAL_KINDS:
                problems.append(f"{where} visual kind {kind!r} is not one of {VISUAL_KINDS}")
            elif kind == "table":
                cols, rows = v.get("columns"), v.get("rows")
                if (not isinstance(cols, list) or not 2 <= len(cols) <= 4
                        or not isinstance(rows, list) or not 1 <= len(rows) <= 7
                        or any(not isinstance(r, list) or len(r) != len(cols) for r in rows)):
                    problems.append(f"{where} table needs 2-4 columns and 1-7 rows of matching width")
                else:
                    tables += 1
            elif kind == "stat":
                if not str(v.get("value", "")).strip():
                    problems.append(f"{where} stat has no value")
                else:
                    stats += 1
            elif kind in DATA_KINDS + PHOTO_GRAPHICS:
                if mdata.normalize(kind, v) is None:
                    problems.append(f"{where} {kind} graphic is missing required fields; fix it or use another visual")
            elif kind == "stock" and not str(v.get("query", "")).strip():
                problems.append(f"{where} stock visual has no query")
            elif kind == "concept" and not str(v.get("prompt", "")).strip() and v.get("image") is None:
                problems.append(f"{where} concept visual needs an image id or a prompt")
            if kind in VISUAL_KINDS and isinstance(narration, str) and kind not in DATA_KINDS:
                prev = chapters[n - 1].get("narration", "") if n and isinstance(chapters[n - 1], dict) else ""
                problems += _check_visual(v, narration, images, where, prev if isinstance(prev, str) else "")
    low, high = word_range(minutes)
    if not low <= total_words <= high:
        problems.append(f"narration totals {total_words} words; needs {low}-{high}")
    if tables < 1:
        problems.append("the video needs at least one table")
    return problems


def collect_images(articles: list[dict], limit: int = 30) -> list[dict]:
    images = []
    for a in articles:
        for im in a.get("images", []):
            if all(im["url"] != x["url"] for x in images):
                images.append(im)
    return images[:limit]


def vet_images(images: list[dict]) -> list[dict]:
    """Keep only article images that actually show a device (photo, render,
    CAD); see vision.py. On any failure the images pass through unchecked."""
    if not images or not os.getenv("GEMINI_API_KEY"):
        return images
    clips = [im for im in images if im.get("video")]
    pairs = [(im, b) for im in images[:24] if not im.get("video") and (b := vision.thumb(im["url"]))]
    verdicts = vision.check([b for _, b in pairs])
    if verdicts is None:
        return images
    kept = []
    for (im, _), v in zip(pairs, verdicts):
        if vision.keep(v):
            kept.append({**im, "seen": f"{v.get('kind', '?')}: {str(v.get('shows', ''))[:80]}"} if v else im)
        else:
            print(f"[research] dropped image ({v.get('kind')}): {im['alt'][:60]}")
    return kept + clips


def write_script(story: dict, articles: list[dict]) -> dict:
    minutes = target_minutes()
    low, high = word_range(minutes)
    allowed = {a["url"] for a in articles}
    images = vet_images(collect_images(articles))
    prompt = WRITE_PROMPT.format(
        product=story["product"], brand=story.get("brand", ""),
        angle=story.get("angle", ""), words=int(minutes * WORDS_PER_MINUTE),
        minutes=minutes, chapters_min=max(5, int(minutes * 0.6)),
        chapters_max=max(7, int(minutes)), articles=_article_block(articles),
        images=_image_block(images), graphics=GRAPHICS_DOC)
    script, problems = None, []
    for attempt in range(3):
        ask = prompt if not problems else (
            prompt + "\n\nYour previous answer was rejected for these problems; fix ALL of them:\n- "
            + "\n- ".join(problems[:25]) + "\n\nPrevious answer:\n" + json.dumps(script)[:20000])
        script = llm.generate(ask, system=WRITE_SYSTEM, want_json=True, temperature=0.8)
        problems = validate(repair(script, images), allowed, minutes, images)
        if not problems:
            break
        print(f"[research] attempt {attempt + 1} rejected: {problems[:5]}")
    if problems:
        raise RuntimeError("Script failed validation after 3 attempts:\n  " + "\n  ".join(problems[:15]))
    script["product"] = story["product"]
    script["brand"] = story.get("brand", "")
    script["sources"] = [{"name": a.get("source", ""), "title": a.get("title", ""), "url": a["url"]}
                         for a in articles]
    script["official_links"] = sorted({l for a in articles for l in a.get("official_links", [])})
    script["images"] = images
    return script


def research(avoid: list[str]) -> dict:
    headlines = news.recent_headlines()
    print(f"[research] {len(headlines)} fresh headlines")
    story = pick_story(headlines, avoid)
    print(f"[research] picked {story['product']!r}: {story.get('angle', '')}")
    articles = news.fetch_sources([a["url"] for a in story["articles"]])
    by_url = {a["url"]: a for a in story["articles"]}
    for art in articles:
        art["source"] = by_url.get(art["url"], {}).get("source", "")
    if len(articles) < 1:
        raise RuntimeError(f"No article about {story['product']!r} could be fetched.")
    print(f"[research] writing from {len(articles)} articles")
    return write_script(story, articles)
