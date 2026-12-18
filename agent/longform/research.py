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
from . import focus, hooks, match, news, vision
from . import script_graphics as sg
from .motion import catalog as mcatalog

STATUSES = ("confirmed", "reported", "rumor")
# Data graphics drawn by the motion engine (agent/longform/motion): each is plain JSON the script fills in.
# Taken from the catalog, so a kind added there is asked for, checked and repaired without touching this file.
PHOTO_GRAPHICS = ("callouts",)   # a graphic laid over a real product photo
DATA_KINDS = tuple(k for k in mcatalog.KINDS if k not in ("title", "table", "stat") + PHOTO_GRAPHICS)
VISUAL_KINDS = ("product", "concept", "table", "stat", "stock") + DATA_KINDS + PHOTO_GRAPHICS
MEDIA_KINDS = ("product", "concept", "stock")
WORDS_PER_MINUTE = 155
FLOOR_WORDS = 450        # a video from thin sources may be this short rather than fail


def target_minutes() -> float:
    try:
        return max(3.0, float(os.getenv("LONGFORM_MINUTES", "5")))
    except ValueError:
        return 5.0


def word_floor(minutes: float = None) -> int:
    return min(FLOOR_WORDS, word_range(minutes)[0])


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

HOOKS (checked automatically). Half of viewers leave in the first 2 seconds,
and every chapter except the verdict is also cut into a standalone YouTube
Short, so the FIRST SENTENCE OF EVERY CHAPTER is a hook a stranger hears cold:
- 12 words or fewer, and it names the product or a number (price, spec, date).
- The surprising fact comes first, context after. "The Razr Flex 2027 costs
  1,799 euros." beats "Foldables are getting wider, and Motorola is ready...".
- No greeting or throat-clearing ("Did you know", "Imagine", "Let's talk
  about", "Here's"), and no word that points back at an earlier chapter ("So",
  "Now", "Of course", "But", "Also", "Underneath that", "This", "It").
- Prefer a flat, specific, slightly shocking statement over a question.
- It must be true and come from the articles like every other claim.
Before writing, put THREE genuinely different candidate opening lines for the
video in "hook_candidates" (one on the most shocking number, one on the
biggest change or loss, one on the open question the video answers), score
each 1-10 for stopping power, specificity and no-context-needed, and open
chapter 1 with the winner word for word.

Source articles:
{articles}

Real images from those articles (id: what the image shows):
{images}

Return JSON exactly in this shape:
{{
 "hook_candidates": [{{"text": "candidate opening line", "stopping_power": 0, "specificity": 0, "no_context": 0}}],
 "hook_choice": 0,
 "title": "YouTube title, <= 90 chars, product name + the single most surprising concrete detail (a number, a loss, a first), e.g. 'iPhone 18 Pro Drops the Camera Bump - Leak Shows It'. Do not default to 'X LEAKS - ...?'",
 "description": "2-3 sentence YouTube description (no timestamps, no links)",
 "tags": ["8-15 search tags"],
 "thumbnail_text": "2-4 WORD thumbnail text, all caps",
 "hero_query": "Wikimedia Commons search for the closest REAL existing product photo, e.g. 'iPhone 16 Pro'",
 "concept_prompt": "photoreal studio product render prompt for the rumored product, describing leaked design details, no text, no logos",
 "chapters": [
  {{
   "title": "short chapter title (<= 32 chars)",
   "short_title": "if this chapter works alone as a YouTube Short: a hook title <= 60 chars naming the product and its one surprising fact, e.g. 'Galaxy S27 Ultra fixes Samsung's worst screen feature'",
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
     {{"kind": "stock", "query": "generic b-roll with no phone, laptop or screen in it, e.g. 'busy factory floor'", "say": "..."}}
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
- In a rumor or leak video the rumored model's LEAKED images (leak renders, CAD drawings, dummy units, case
  leaks, leaker photos from the articles above) are the main visuals. Give nearly every chapter a "concept" visual
  of the rumored model (it may appear in a chapter that does not name it) and set "image" to the id of the best
  leak picture for that moment. A rumored model is never shown by a phone that merely looks similar.
- "stock" only while the narration is generic (people, offices, factories),
  never when a product is named. Stock footage NEVER shows a phone, tablet, laptop, watch, screen or any other
  device (so no "smartphone", "phone", "iphone", "android", "laptop", "screen", "device" or "gadget" in its query):
  stock devices are random other products. When the words are about a device, show that product (product or
  concept visual) or draw a graphic (stat, list, keyword, table) instead."""


GRAPHICS_DOC = sg.graphics_doc()   # one example line per kind; write_script rebuilds it so dates stay ahead of today


def _headline_table(items: list[dict]) -> str:
    rows = []
    for n, i in enumerate(items):
        date = i["published"].strftime("%m-%d") if i.get("published") else "?"
        rows.append(f"{n} | {i['source']} | {date} | {i['title']} | {i['summary'][:160]}")
    return "\n".join(rows)


def pick_story(headlines: list[dict], avoid: list[str], focus_on: bool = False) -> dict:
    if not headlines:
        raise RuntimeError("No tech headlines could be fetched from any feed.")
    pool = (focus.first(headlines) if focus_on else headlines)[:150]
    choice = llm.generate(
        PICK_PROMPT.format(headlines=_headline_table(pool),
                           avoid=", ".join(avoid[-40:]) or "none",
                           minutes=target_minutes()) + focus.pick_note(focus_on),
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
                  previous: str = "", main: str = "") -> list[str]:
    """What's on screen must be what's being said (in this chapter, or the
    one before it when this chapter carries on with the same subject). The
    video's own product may be shown in any chapter."""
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
        elif not (match.mentioned(name, narration) or match.mentioned(name, previous) or match.same_model(name, main)):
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


# Generic footage with no consumer device in it: a phone in a stock clip is never the phone being discussed.
FALLBACK_QUERIES = ("modern office team meeting", "factory assembly line workers", "city street at night",
                    "abstract light streaks")
GRAPHIC_KINDS = DATA_KINDS + PHOTO_GRAPHICS + ("table", "stat")
_NESTED_KEYS = ("script", "video", "result", "output", "data")


def unwrap_script(script):
    """Gemini sometimes wraps the script in a list or a one-key object, or sends it as a JSON string."""
    for _ in range(3):
        if isinstance(script, str):
            try:
                script = json.loads(script)
            except ValueError:
                return script
        if isinstance(script, list) and len(script) == 1:
            script = script[0]
        elif isinstance(script, dict) and "chapters" not in script:
            inner = next((script[k] for k in _NESTED_KEYS if isinstance(script.get(k), dict) and "chapters" in script[k]), None)
            if inner is None:
                return script
            script = inner
        else:
            break
    return script


def _visual_dict(x):
    if isinstance(x, str):
        try:
            x = json.loads(x)
        except ValueError:
            return None
    return dict(x) if isinstance(x, dict) else None


def _tidy_chapter(ch: dict):
    """Wrong container types around a chapter's text, claims and visuals."""
    nar = ch.get("narration")
    if isinstance(nar, (list, tuple)):
        ch["narration"] = " ".join(str(x).strip() for x in nar if isinstance(x, (str, int, float)))
    if "claims" in ch:
        claims = ch["claims"]
        claims = [claims] if isinstance(claims, dict) else claims if isinstance(claims, list) else []
        for c in claims:
            if isinstance(c, dict):
                status = sg.claim_status(c.get("status"))
                if status:
                    c["status"] = status
        ch["claims"] = claims
    vis = ch.get("visuals")
    if isinstance(vis, str):
        try:
            vis = json.loads(vis)
        except ValueError:
            return
    if isinstance(vis, dict):
        vis = [vis]
    if isinstance(vis, list):
        ch["visuals"] = vis


def _say_near(narration: str, at: int, total: int, used: set) -> str:
    """3-6 words copied from the narration near where the n-th of `total` visuals should appear."""
    sents = [s.strip() for _, s in match.sentences(narration) if s.strip()]
    target = at / max(total, 1) * (len(sents) - 1)
    for i in sorted(range(len(sents)), key=lambda i: abs(i - target)):
        words = sents[i].split()
        for k in (6, 5, 4, 3):
            say = " ".join(words[:k])
            if len(words) >= 3 and say not in used and match.phrase_index(say, narration) >= 0:
                used.add(say)
                return say
    return ""


def _snap_say(say, narration: str) -> str:
    """The narration phrase closest to a "say" that is not an exact quote, or "" when none is close."""
    tok = lambda w: re.sub(r"[^a-z0-9]+", "", w.lower())
    want = {tok(w) for w in str(say or "").split()} - {""}
    words = narration.split()
    toks = [tok(w) for w in words]
    n = min(max(len(str(say or "").split()), 3), 10, len(words))
    best, at = 0.0, -1
    for i in range(len(words) - n + 1):
        score = len(want & set(toks[i:i + n])) / len(want) if want else 0.0
        if score > best + 1e-9:
            best, at = score, i
    cand = " ".join(words[at:at + n]) if best >= 0.5 else ""
    return cand if cand and match.phrase_index(cand, narration) >= 0 else ""


def _fix_say(v: dict, narration: str, at: int, total: int, used: set):
    """A "say" must be words from the narration. Snap a near miss to the closest phrase; failing that, take words
    from where the visual falls in the chapter; a graphic just loses it (the editor places it)."""
    say = v.get("say")
    if isinstance(say, str) and match.phrase_index(say, narration) >= 0:
        used.add(say)
        return
    if not narration.strip() or (v.get("kind") not in MEDIA_KINDS + PHOTO_GRAPHICS and "say" in v):
        v.pop("say", None)
        return
    if v.get("kind") in MEDIA_KINDS + PHOTO_GRAPHICS:
        fixed = _snap_say(say, narration) if isinstance(say, str) else ""
        fixed = fixed or _say_near(narration, at, total, used)
        if fixed:
            used.add(fixed)
            v["say"] = fixed
        else:
            v.pop("say", None)


def _stand_in(product: str, narration: str, at: int, total: int, used: set, rumor: bool = False) -> dict:
    """What replaces a graphic nobody can draw: a picture of the product the narration names (any rumored
    product, in a rumor video), else generic footage without devices."""
    if match.has_model(product) and (rumor or match.mentioned(product, narration)):
        v = {"kind": "concept", "product": product, "prompt": product} if rumor else {"kind": "product", "product": product}
    else:
        v = {"kind": "stock", "query": FALLBACK_QUERIES[len(used) % len(FALLBACK_QUERIES)]}
    say = _say_near(narration, at, total, used)
    if say:
        v["say"] = say
    return v


def repair(script, images: list[dict], notes: list = None, *, product: str = "", tables: bool = True,
           always: bool = False):
    """Fixes, in place, the mistakes a small model keeps repeating instead of rejecting the whole script for them.
    Graphics are coerced into shape (script_graphics.coerce) and run through data.normalize; one that still cannot
    be drawn is removed and, if the chapter would be left thin (or always=True), replaced by a picture of the
    product or generic footage. `notes` collects what was removed, to tell Gemini if it must write again.
    A photo of the wrong model is dropped (the visual falls back to a search for the right one), and a
    product/concept visual for a model the narration never names is removed when the chapter has other visuals left.
    Returns the script (unwrapped if it came inside a list)."""
    script = unwrap_script(script)
    notes = notes if notes is not None else []
    if not isinstance(script, dict) or not isinstance(script.get("chapters"), list):
        return script
    chapters = script["chapters"]
    rumor = match.rumored(script)
    for n, ch in enumerate(chapters):
        if not isinstance(ch, dict):
            continue
        _tidy_chapter(ch)
        if not isinstance(ch.get("visuals"), list):
            continue
        narration = ch.get("narration") if isinstance(ch.get("narration"), str) else ""
        prev = chapters[n - 1].get("narration", "") if n and isinstance(chapters[n - 1], dict) else ""
        prev = prev if isinstance(prev, str) else ""
        kept, holes, used = [], [], set()
        for i, raw in enumerate(ch["visuals"]):
            v = _visual_dict(raw)
            where = f"chapter {n} visual {i}"
            kind = sg.canonical_kind(v) if v is not None else None
            if kind not in VISUAL_KINDS:
                notes.append(f"{where}: kind {v.get('kind') if v else raw!r} is not one of {VISUAL_KINDS}")
                holes.append(len(kept))
                continue
            if kind in GRAPHIC_KINDS:
                fixed, clean = sg.fix(kind, v)
                if kind == "table" and tables and clean is None:
                    pass                        # a script needs its table: validate() reports what is wrong
                elif clean is None or (kind == "table" and not tables):
                    notes.append(f"{where} {kind}: {sg.needs(kind)}")
                    holes.append(len(kept))
                    continue
                if clean:
                    fixed.update({k: x for k, x in clean.items() if x is not None})
                v = fixed
            else:
                v["kind"] = kind
            if v["kind"] == "stock" and match.is_device_query(str(v.get("query", ""))):
                v = match.swap_device_stock(v, product, rumor, narration, prev)
                if v is None:
                    notes.append(f"{where} stock: footage of devices is never used; show the product or a graphic")
                    holes.append(len(kept))
                    continue
            if v.get("kind") in ("product", "concept") + PHOTO_GRAPHICS:
                say = v.get("say")
                name = str(v.get("product") or v.get("query") or "")
                if name.strip() and not match.has_model(name):
                    if v["kind"] in PHOTO_GRAPHICS:
                        continue          # callouts need a photo of an exact model
                    # "ChatGPT Mac App" has no model number: search footage for it instead.
                    v.clear()
                    v.update({"kind": "stock", "query": name, **({"say": say} if say else {})})
                    if match.is_device_query(name):
                        v = match.swap_device_stock(v, product, rumor, narration, prev)
                        if v is None:
                            holes.append(len(kept))
                            continue
                    _fix_say(v, narration, i, len(ch["visuals"]), used)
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
                if (match.has_model(name) and narration and not match.same_model(name, product)
                        and not (match.mentioned(name, narration) or match.mentioned(name, prev))):
                    continue
            _fix_say(v, narration, i, len(ch["visuals"]), used)
            kept.append(v)
        need = len(holes) if always else max(0, min(len(holes), 2 - len(kept)))
        for k, at in enumerate(holes[:need]):
            kept.insert(min(at + k, len(kept)), _stand_in(product, narration, at + k, len(kept) + 1, used, rumor))
        if kept:
            ch["visuals"] = kept
    return script


def validate(script: dict, allowed_urls: set[str], minutes: float = None,
             images: list[dict] = None, min_words: int = None) -> list[str]:
    """Problems with a written script; empty means publishable. min_words lowers the length floor."""
    if not isinstance(script, dict):
        return ["script is not a JSON object"]
    problems = []
    images = images if images is not None else script.get("images") or []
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
        claims = ch.get("claims") or []
        if not isinstance(claims, list):
            problems.append(f"{where} claims must be a list of objects")
            claims = []
        for c in claims:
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
        for i, v in enumerate(visuals):
            kind = v.get("kind") if isinstance(v, dict) else None
            if kind not in VISUAL_KINDS:
                problems.append(f"{where} visual {i} kind {kind!r} is not one of {VISUAL_KINDS}")
            elif kind == "table":
                cols, rows = v.get("columns"), v.get("rows")
                if (not isinstance(cols, list) or not 2 <= len(cols) <= 4
                        or not isinstance(rows, list) or not 1 <= len(rows) <= 7
                        or any(not isinstance(r, list) or len(r) != len(cols) for r in rows)):
                    problems.append(f"{where} visual {i} table needs 2-4 columns and 1-7 rows of matching width")
                else:
                    tables += 1
            elif kind == "stat":
                if not str(v.get("value", "")).strip():
                    problems.append(f"{where} visual {i} stat has no value")
                else:
                    stats += 1
            elif kind in DATA_KINDS + PHOTO_GRAPHICS:
                if sg.norm(kind, v) is None:
                    problems.append(f"{where} visual {i} {kind} graphic is missing required fields: {sg.needs(kind)}")
            elif kind == "stock" and not str(v.get("query", "")).strip():
                problems.append(f"{where} visual {i} stock visual has no query")
            elif kind == "stock" and match.is_device_query(str(v.get("query"))):
                problems.append(f"{where} visual {i} stock query {v.get('query')!r} would show devices; "
                                "show the product or a graphic instead")
            elif kind == "concept" and not str(v.get("prompt", "")).strip() and v.get("image") is None:
                problems.append(f"{where} visual {i} concept visual needs an image id or a prompt")
            if kind in VISUAL_KINDS and isinstance(narration, str) and kind not in DATA_KINDS:
                prev = chapters[n - 1].get("narration", "") if n and isinstance(chapters[n - 1], dict) else ""
                problems += _check_visual(v, narration, images, where, prev if isinstance(prev, str) else "",
                                         str(script.get("product") or ""))
    low, high = word_range(minutes)
    low = low if min_words is None else min(low, min_words)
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


def is_length_problem(problem: str) -> bool:
    """A problem more narration would fix: a script, chapter or Short that is too short."""
    return bool(re.search(r"narration is under \d+ words", problem)) or _too_short(problem)


def _too_short(problem: str) -> bool:
    m = re.search(r"narration (?:totals|is) (\d+) words; needs (\d+)-", problem)
    return bool(m and int(m.group(1)) < int(m.group(2)))


def narration_words(script) -> int:
    chapters = script.get("chapters") if isinstance(script, dict) else None
    return sum(len(c["narration"].split()) for c in chapters if isinstance(c, dict) and isinstance(c.get("narration"), str)) \
        if isinstance(chapters, list) else 0


def lengthen(script, articles_text: str, low: int, high: int, system: str = WRITE_SYSTEM) -> bool:
    """One targeted follow-up for a script that is fine except too short: Gemini sends back longer narration for the
    chapters that need it, and everything else (visuals, claims, titles) stays as written. True if any chapter grew."""
    chapters = script.get("chapters") if isinstance(script, dict) else None
    if not isinstance(chapters, list):
        return False
    counts = [len(c["narration"].split()) if isinstance(c, dict) and isinstance(c.get("narration"), str) else 0 for c in chapters]
    total = sum(counts)
    target = min(int(low * 1.15), int(high * 0.95))
    if not chapters or total < 20 or total >= target:
        return False
    scale = min(target / total, 3.5)
    wants = {n: max(int(c * scale), 45 if c < 25 else c + 10) for n, c in enumerate(counts) if isinstance(chapters[n], dict)}
    lines = [f"{n}: {chapters[n].get('title', '')!r} - now {counts[n]} words, write about {w}" for n, w in wants.items()]
    current = "\n\n".join(f"[{n}] {chapters[n].get('narration', '')}" for n in wants)
    ask = (f"A script is fine except its narration is too short: {total} words, and it needs {low}-{high}. Lengthen the "
           "narration of the chapters below. Keep every existing sentence exactly as written and in order (the first "
           "sentence of every chapter most of all: each is a hook that must stay first), and add new sentences after them. New sentences use ONLY "
           "facts from the articles, attributed to their outlet in the sentence, in the same voice; no repeats, no filler, "
           "no markup.\n\nChapters (index: title - length):\n" + "\n".join(lines)
           + "\n\nCurrent narration:\n" + current + "\n\nSource articles:\n" + articles_text
           + "\n\nReturn JSON exactly: {\"narration\": {\"<index>\": \"the full new narration of that chapter\", ...}}")
    try:
        reply = llm.generate(ask, system=system, want_json=True, temperature=0.6)
    except Exception as e:  # noqa: BLE001 - the script is still usable as it is
        print(f"[research] lengthening failed: {e}")
        return False
    new = reply.get("narration", reply.get("chapters", reply)) if isinstance(reply, dict) else reply
    pairs = new.items() if isinstance(new, dict) else enumerate(new) if isinstance(new, list) else []
    grew = False
    for key, text in pairs:
        text = text.get("narration") if isinstance(text, dict) else " ".join(text) if isinstance(text, list) else text
        try:
            n = int(key)
        except (TypeError, ValueError):
            continue
        if n in wants and isinstance(text, str) and len(text.split()) > counts[n]:
            chapters[n]["narration"] = text.strip()
            grew = True
    return grew


def write_script(story: dict, articles: list[dict]) -> dict:
    minutes = target_minutes()
    low, high = word_range(minutes)
    floor = word_floor(minutes)
    allowed = {a["url"] for a in articles}
    images = vet_images(collect_images(articles))
    prompt = WRITE_PROMPT.format(
        product=story["product"], brand=story.get("brand", ""),
        angle=story.get("angle", ""), words=int(minutes * WORDS_PER_MINUTE),
        minutes=minutes, chapters_min=max(5, int(minutes * 0.6)),
        chapters_max=max(7, int(minutes)), articles=_article_block(articles),
        images=_image_block(images), graphics=sg.graphics_doc())
    script, problems, notes, best, fallback = None, [], [], None, None
    for attempt in range(3):
        base, shown = (best[1], best[2]) if best else (script, problems)
        ask = prompt if not shown else (
            prompt + "\n\nYour previous answer was rejected for these problems; fix ALL of them:\n- "
            + "\n- ".join((shown + [f"removed, write it again or use another visual: {x}" for x in notes])[:25])
            + "\n\nPrevious answer:\n" + json.dumps(base, default=str)[:20000])
        script = llm.generate(ask, system=WRITE_SYSTEM, want_json=True, temperature=0.8)
        notes = []
        script = repair(script, images, notes, product=story["product"])
        if isinstance(script, dict):
            script["product"] = story["product"]      # the video's own product may be shown in any chapter
        problems = validate(script, allowed, minutes, images)
        if problems and all(is_length_problem(p) for p in problems) and lengthen(script, _article_block(articles), low, high):
            print(f"[research] attempt {attempt + 1} was short; lengthened to {narration_words(script)} words")
            script = repair(script, images, notes, product=story["product"])
            problems = validate(script, allowed, minutes, images)
        weak = hooks.chapter_problems(script)
        if not problems and weak and attempt < 2:
            print(f"[research] attempt {attempt + 1} has weak hooks: {weak[:4]}")
            if fallback is None or len(weak) < best[0][1]:
                best = ((0, len(weak)), script, weak)
                fallback = script                   # publishable as it is: a retry may only improve the hooks
            problems = weak
            continue
        if not problems:
            if weak:
                print(f"::warning::Shipping with weak hooks: {weak[:4]}")
            break
        soft = validate(script, allowed, minutes, images, min_words=floor)
        if not soft:
            print(f"[research] accepting a shorter script ({narration_words(script)} words): sources are thin")
            problems = []
            break
        print(f"[research] attempt {attempt + 1} rejected: {problems[:5]}")
        rank = (len(soft), -narration_words(script))
        if best is None or rank < best[0]:
            best = (rank, script, problems)
    if problems and fallback is not None:
        print(f"::warning::Retries did not fix the hooks; shipping the earlier script: {best[2][:4]}")
        script, problems = fallback, []
    if problems:
        raise RuntimeError("Script failed validation after 3 attempts:\n  " + "\n  ".join((best[2] if best else problems)[:15]))
    script["product"] = story["product"]
    script["brand"] = story.get("brand", "")
    script["sources"] = [{"name": a.get("source", ""), "title": a.get("title", ""), "url": a["url"]}
                         for a in articles]
    script["official_links"] = sorted({l for a in articles for l in a.get("official_links", [])})
    script["images"] = images
    return script


def research(avoid: list[str], focus_on: bool = False) -> dict:
    headlines = news.recent_headlines()
    print(f"[research] {len(headlines)} fresh headlines")
    story = pick_story(headlines, avoid, focus_on)
    print(f"[research] picked {story['product']!r}: {story.get('angle', '')}")
    articles = news.fetch_sources([a["url"] for a in story["articles"]])
    by_url = {a["url"]: a for a in story["articles"]}
    for art in articles:
        art["source"] = by_url.get(art["url"], {}).get("source", "")
    if len(articles) < 1:
        raise RuntimeError(f"No article about {story['product']!r} could be fetched.")
    print(f"[research] writing from {len(articles)} articles")
    script = write_script(story, articles)
    script["_articles"] = articles      # the clip Shorts are written from the same articles (main.py)
    return script
