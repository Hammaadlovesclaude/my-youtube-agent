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
from . import news

STATUSES = ("confirmed", "reported", "rumor")
VISUAL_KINDS = ("product", "concept", "table", "stat", "stock")
WORDS_PER_MINUTE = 155


def target_minutes() -> float:
    try:
        return max(3.0, float(os.getenv("LONGFORM_MINUTES", "9")))
    except ValueError:
        return 9.0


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
{chapters_min}-{chapters_max} chapters. The first chapter is a 20-40 second
cold-open hook that teases the most surprising detail; the last chapter is a
verdict ("should you wait / buy") with a question for the comments.

Source articles:
{articles}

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
   "narration": "what the narrator says in this chapter",
   "claims": [{{"text": "one factual claim made in this chapter", "status": "confirmed|reported|rumor",
               "source": "outlet or person", "url": "one of the article URLs"}}],
   "visuals": [
     {{"kind": "product", "query": "Wikimedia Commons search for a real photo of an existing product"}},
     {{"kind": "concept", "prompt": "photoreal render prompt of the rumored product/feature"}},
     {{"kind": "table", "title": "table title", "columns": ["Spec", "Old model", "Rumored"],
       "rows": [["Chip", "M4", "M5"], ["Price", "$599", "$399"]]}},
     {{"kind": "stat", "value": "$399", "label": "rumored starting price"}},
     {{"kind": "stock", "query": "generic b-roll, e.g. 'person typing on laptop'"}}
   ]
  }}
 ]
}}
Each chapter needs 2-5 visuals in the order they should appear. Use at least
two tables (spec comparisons, price tiers, timelines) and two stats across the
video, filled ONLY with numbers from the articles. Use "concept" for anything
unreleased, "product" for things that exist today."""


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


def validate(script: dict, allowed_urls: set[str], minutes: float = None) -> list[str]:
    """Problems with a written script; empty means publishable."""
    problems = []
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
            elif kind in ("product", "stock") and not str(v.get("query", "")).strip():
                problems.append(f"{where} {kind} visual has no query")
            elif kind == "concept" and not str(v.get("prompt", "")).strip():
                problems.append(f"{where} concept visual has no prompt")
    low, high = word_range(minutes)
    if not low <= total_words <= high:
        problems.append(f"narration totals {total_words} words; needs {low}-{high}")
    if tables < 1:
        problems.append("the video needs at least one table")
    return problems


def write_script(story: dict, articles: list[dict]) -> dict:
    minutes = target_minutes()
    low, high = word_range(minutes)
    allowed = {a["url"] for a in articles}
    prompt = WRITE_PROMPT.format(
        product=story["product"], brand=story.get("brand", ""),
        angle=story.get("angle", ""), words=int(minutes * WORDS_PER_MINUTE),
        minutes=minutes, chapters_min=max(5, int(minutes * 0.6)),
        chapters_max=max(7, int(minutes)), articles=_article_block(articles))
    script, problems = None, []
    for attempt in range(3):
        ask = prompt if not problems else (
            prompt + "\n\nYour previous answer was rejected for these problems; fix ALL of them:\n- "
            + "\n- ".join(problems[:25]) + "\n\nPrevious answer:\n" + json.dumps(script)[:20000])
        script = llm.generate(ask, system=WRITE_SYSTEM, want_json=True, temperature=0.8)
        problems = validate(script, allowed, minutes)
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
