"""Writes one explainer EDL: topic -> Wikipedia research -> script -> fact-check -> photos -> JSON file.

  python -m agent.explainer.write --date 2026-12-19            # content/explainer/2026-12-19.json
  python -m agent.explainer.write --date D --edl-in draft.json # skip the model: validate + resolve photos only

Gemini calls: 1 topic pick, 1 script, 1-2 fact-checks, up to 3 repairs, 2-4 batched photo checks
(budget.py). Every fact has to come from the fetched Wikipedia text.
"""
import argparse
import copy
import json
import os
import sys
from datetime import date as _date

from .. import llm
from ..longform import focus
from . import budget as budgetmod, history, photos, research, schema
from .blender import registry

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
MAX_REPAIRS = 3
OURS = ("topic", "wiki_title", "sources")      # set from the research, never the model's to rewrite
WORKDIR = os.path.join(ROOT, "workdir", "explainer_write")


def fill(template: str, **kw) -> str:
    for k, v in kw.items():
        template = template.replace(f"<<{k}>>", str(v))
    return template


TOPIC_PROMPT = """You choose the topic of today's video for a YouTube channel about tech.
The format is an EVERGREEN EXPLAINER on tech history: "How X became Y", "Why X ...", "The chip / company /
product / idea that ...". It must be a real story that has a well-developed English Wikipedia article (and
related articles) with dates, people and numbers in it, and a clear arc: a beginning, a struggle, a turn.
Not news, not rumours, not a product review, not a how-to.<<focus>>

Already covered or queued (never repeat or overlap these):
<<covered>>

Return JSON only:
{"candidates": [{"topic": "How a gaming chip company ended up running AI", "wiki_title": "Nvidia",
  "related_wiki_titles": ["CUDA", "AlexNet", "GeForce 256"], "angle": "one sentence: the arc of the story"}]}
Give 6 candidates, best first. wiki_title and related_wiki_titles must be EXACT English Wikipedia article titles
(3-4 related ones that cover the turning points)."""

FOCUS_NOTE = """
Until 2027-01-01 lean (not exclusively) towards AI, chips and big tech: most candidates should be about them,
but keep a mix of other tech history too."""

WRITE_PROMPT = """You write the script of a 6-9 minute YouTube explainer video for a tech channel.
Topic: <<topic>>
Angle: <<angle>>

Voice: a smart friend telling a story they find fascinating. Plain words, concrete details, short sentences,
a little dry humour is fine. No hype words, no "in this video", no "let's dive in", no filler.

THE ONLY FACTS YOU MAY USE ARE IN THE SOURCE TEXT BELOW. Every number, date, name, title, quote and claim must be
there. Do not add anything from memory. Where the source is vague about a date or figure, hedge in the script
("around 1999", "in the early 2000s", "roughly") rather than guess. Do not say "first" or "only" or "biggest" unless
the source says so.

SOURCE TEXT
<<sources>>
END OF SOURCE TEXT

LENGTH AND SHAPE
- 1000-1250 words of narration in total (the "say" fields). 7-10 chapters. Count the words.
- Chapter 0 is a cold open of 3-5 beats. Its first beat is the hook: one startling specific fact or a question
  the video answers. The last chapter wraps up the answer, then a "recap" beat, then a final "end_card" beat.
  Every beat has narration, the recap and the end_card too.
- A beat is 1-2 short sentences (at most ~28 words), spoken as written, with ONE visual.
- Chapter titles are short and plain (2-4 words), e.g. "A Booth at Denny's".

VISUALS (every beat has one)
- {"type": "photo", "query": "..."}: a REAL photo from Wikimedia Commons. Use photos wherever a beat names a real,
  photographable person, product, building, place or event: aim for roughly a third of the beats, more or fewer as
  the story needs, and never fewer than 6. The query names exactly that thing the way a Commons file would be
  titled, 2-6 words: "Jensen Huang 2024", "Intel 4004 processor", "Apple Park Cupertino". Never generic ("chip",
  "technology", "office"). Only things that exist and were photographed.
- {"type": "blender", "template": "<name>", "params": {"accent": "lime|cyan|amber|magenta|white", "variant": 0-2,
  "seed": 1-99}}: a 3D animated shot. About 15% of the beats (5-8 in the whole video, never more than 8). Pick by meaning; vary accent/variant; one
  template at most twice in the video. Templates:
<<templates>>
- {"type": "mg", "kind": "...", ...}: a motion graphic for everything else (numbers, dates, names, comparisons).
  Kinds and their parameters:
<<mg>>
Rules: never the same visual kind twice in a row (two photos back to back is a repeat; so is the same mg kind or
the same 3D template). Use a good spread of mg kinds. Numbers on screen must match the narration and the source.

Return ONE JSON object only:
{"title": "<= 70 chars, a promise or a question, no clickbait caps",
 "topic": "<<topic>>", "wiki_title": "<<wiki_title>>",
 "description_hook": "2-3 sentences for the video description",
 "tags": ["8-14 lowercase tags"],
 "thumbnail_text": {"lines": ["HOW A GAMING", "CHIP WON", "THE AI WORLD"], "number": "$5,000,000,000,000"},
 "chapters": [{"title": "...", "beats": [{"say": "...", "visual": {...}}]}]}
thumbnail_text: 3 short lines (2 if the idea is tiny), each at most 18 characters, ALL CAPS, the last line being the
payoff; "number" is one striking figure or date from the video (at most 24 characters)."""

CHECK_PROMPT = """You are a strict fact-checker. Below is a video script, numbered by beat, and the SOURCE TEXT it
must be based on. Check every claim in each beat's "say" (numbers, dates, names, titles, quotes, who did what,
causes, and words like "first", "only", "biggest") and the numbers or text in its visual, against the SOURCE TEXT.
A claim is supported only if the source text says it or it follows directly from what the source says.

For each beat that has a problem, return what to do:
- "rewrite": give a corrected "say" that keeps the meaning but uses only supported facts, hedging uncertain dates
  ("around", "in the early 2000s"). If the beat's visual shows a wrong number or text, also give the corrected
  "visual" (same type and kind, full object).
- "drop": the beat cannot be fixed (an unsupported claim is its whole point).
Beats that are fully supported must NOT be listed. Do not invent new facts when rewriting.

Return JSON only: {"issues": [{"i": 12, "verdict": "rewrite", "say": "...", "visual": {...}, "reason": "..."}]}

SOURCE TEXT
<<sources>>
END OF SOURCE TEXT

SCRIPT
<<script>>"""

REPAIR_PROMPT = """This video script has the problems listed under ERRORS. Return ONLY the changes that fix them, never the
whole script. Beats are numbered [0], [1], ... in the SCRIPT below. Keep the facts, the order and the voice.

Return ONE JSON object:
{"changes": [{"i": 12, "say": "new narration (leave out to keep it)", "visual": {...} (leave out to keep it)}],
 "inserts": [{"after": 12, "say": "...", "visual": {...}}],
 "splits": [{"before": 20, "title": "New Chapter"}],
 "fields": {"title": "...", "tags": [...], "description_hook": "...", "thumbnail_text": {"lines": [...], "number": "..."}}}
- "changes" replaces parts of an existing beat. "inserts" adds a new beat after an existing one, in the same chapter.
  "splits" starts a new chapter at an existing beat (only when there are too few chapters). "fields" only for errors
  about the title, tags, description_hook or thumbnail_text. Use empty lists for what you do not need.
- A script that is too short is fixed with "inserts": new beats of 20-28 words spread over the middle chapters, each
  telling a further detail that IS in the source text and not yet in the script. A beat that says again what another
  beat already says is thrown away and does not count. Never insert after the last beat.
- A new visual must differ in kind from the beats before and after it.

ERRORS
<<errors>>

RULES RECAP: <<recap>>

MOTION GRAPHIC KINDS
<<mg>>

THE ONLY FACTS YOU MAY USE ARE IN THIS SOURCE TEXT (hedge vague dates; add nothing from memory):
<<sources>>
END OF SOURCE TEXT

SCRIPT
<<script>>"""

RULES_RECAP = ("1000-1250 words of narration; 7-10 chapters; beats of 1-2 sentences; photo beats have a specific "
               "'query'; 3D beats have a template from the list and at most 2 uses of one template; never the same "
               "visual kind twice in a row; the last beat is the end_card and the last chapter has a recap.")


def pick_topic(budget, today: str) -> dict:
    done = history.covered()
    covered_text = "\n".join(f"- {c['topic']} ({c['wiki_title']})" for c in done) or "(nothing yet)"
    out = budget.generate("topic", fill(TOPIC_PROMPT, covered=covered_text,
                                        focus=FOCUS_NOTE if focus.active() else ""), want_json=True, temperature=0.9)
    cands = out.get("candidates", out) if isinstance(out, dict) else out
    for c in cands:
        if not isinstance(c, dict) or not c.get("wiki_title") or not c.get("topic"):
            continue
        if history.is_repeat(c["topic"], c["wiki_title"], done):
            print(f"[write] skipping repeat: {c['topic']}")
            continue
        try:
            sources = research.gather(c["wiki_title"], c.get("related_wiki_titles", []))
        except RuntimeError as e:
            print(f"[write] {c['topic']}: {e}")
            continue
        if sum(len(s["text"]) for s in sources) < 9000:
            print(f"[write] {c['topic']}: too little source text")
            continue
        if history.is_repeat(c["topic"], sources[0]["title"], done):
            continue
        return {**c, "wiki_title": sources[0]["title"], "sources": sources}
    raise RuntimeError("no usable topic: every candidate was a repeat or had no Wikipedia article")


def _script_text(edl: dict, full: bool = False) -> str:
    """The script numbered by beat. `full`: with chapter titles, whole visuals and the other fields, for repairs."""
    if full:
        head = {k: edl.get(k) for k in ("title", "description_hook", "tags", "thumbnail_text")}
        rows, n = [json.dumps(head, ensure_ascii=False)], 0
        for ch in edl.get("chapters", []):
            rows.append(f"== CHAPTER: {ch.get('title')}")
            for b in ch.get("beats", []):
                rows.append(f"[{n}] {b.get('say')}   (visual: {json.dumps(b.get('visual'), ensure_ascii=False)})")
                n += 1
        return "\n".join(rows)
    rows = []
    for i, b in enumerate(schema.beats(edl)):
        v = b["visual"]
        shown = {k: x for k, x in v.items() if k not in ("type", "query", "asset", "url", "credit", "params", "template")}
        rows.append(f"[{i}] {b['say']}" + (f"   (on screen: {v.get('kind')} {json.dumps(shown, ensure_ascii=False)})"
                                          if v.get("type") == "mg" else f"   (visual: {v.get('type')})"))
    return "\n".join(rows)


def apply_factcheck(edl: dict, issues: list) -> list[str]:
    """Applies rewrites and drops in place. Returns a log line per change."""
    log = []
    flat = schema.beats(edl)
    drops = set()
    for it in issues if isinstance(issues, list) else []:
        try:
            i = int(it["i"])
            b = flat[i]
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        reason = str(it.get("reason", ""))[:160]
        if it.get("verdict") == "drop":
            drops.add(i)
            log.append(f"beat {i} dropped ({reason}): {b['say']}")
        elif it.get("verdict") == "rewrite" and isinstance(it.get("say"), str) and it["say"].strip():
            log.append(f"beat {i} rewritten ({reason}): {b['say']}  ->  {it['say'].strip()}")
            b["say"] = it["say"].strip()
            nv = it.get("visual")
            if (isinstance(nv, dict) and nv.get("type") == "mg" and b["visual"].get("type") == "mg"
                    and nv.get("kind") == b["visual"].get("kind")):
                b["visual"] = nv
                log.append(f"beat {i} on-screen text corrected")
    if drops:
        keep = [i for i in range(len(flat)) if i not in drops]
        n = 0
        for ch in edl["chapters"]:
            rows = []
            for b in ch["beats"]:
                if n in keep:
                    rows.append(b)
                n += 1
            ch["beats"] = rows
        edl["chapters"] = [ch for ch in edl["chapters"] if ch["beats"]]
    return log


def apply_repair(edl: dict, reply) -> dict:
    """A copy of the script with the model's changes in it. Entries that make no sense are ignored."""
    new = copy.deepcopy(edl)
    if not isinstance(reply, dict):
        return new
    if isinstance(reply.get("chapters"), list):          # a whole script after all
        return {**reply, **{k: edl[k] for k in OURS if k in edl}}

    def rows(key):
        return [r for r in reply.get(key) or [] if isinstance(r, dict)]

    def index(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < len(flat) else None

    flat = schema.beats(new)
    for r in rows("changes"):
        i = index(r.get("i"))
        if i is None:
            continue
        if isinstance(r.get("say"), str) and r["say"].strip():
            flat[i]["say"] = r["say"].strip()
        if isinstance(r.get("visual"), dict) and not schema.visual_problems(r["visual"]):
            flat[i]["visual"] = r["visual"]
            flat[i].pop("auto", None)
    inserts, splits = {}, {}
    for r in rows("inserts"):
        i = index(r.get("after"))
        if i is not None and i < len(flat) - 1 and isinstance(r.get("say"), str) and r["say"].strip():
            inserts.setdefault(i, []).append({"say": r["say"].strip(), "visual": r.get("visual")})
    for r in rows("splits"):
        i = index(r.get("before"))
        if i is not None and isinstance(r.get("title"), str) and r["title"].strip():
            splits[i] = r["title"].strip()
    chapters, n = [], 0
    for ch in new["chapters"]:
        chapters.append({**ch, "beats": []})
        for k, b in enumerate(ch["beats"]):
            if k and n in splits:
                chapters.append({"title": splits[n], "beats": []})
            chapters[-1]["beats"] += [b] + inserts.get(n, [])
            n += 1
    new["chapters"] = chapters
    fields = reply.get("fields")
    if isinstance(fields, dict):
        new.update({k: fields[k] for k in ("title", "tags", "description_hook", "thumbnail_text") if fields.get(k)})
    return new


def _checked(edl: dict) -> tuple[list[str], list[str], tuple]:
    """(errors, warnings, badness): badness orders two versions of a script, smaller is better."""
    schema.normalize(edl)
    errors, warnings = schema.validate(edl)
    try:
        wc = schema.words(edl)
    except (KeyError, TypeError, AttributeError):
        wc = 0
    lo, hi = schema.WORDS_SOFT
    return errors, warnings, (len(errors), max(0, lo - wc, wc - hi))


def validated(edl: dict, budget, sources_text: str, log: list, lengthen: bool = False) -> tuple[dict, list[str]]:
    """normalize + validate, spending up to MAX_REPAIRS model calls on fixes. A repair that does not make the script
    better is thrown away. `lengthen`: also try once to bring a valid but short script up to the usual length.
    Raises with every error if still bad."""
    chapters = edl.get("chapters")
    if not isinstance(chapters, list) or not all(isinstance(c, dict) and isinstance(c.get("beats"), list) for c in chapters):
        _keep_failed(edl, ["no usable chapters"])
        raise ValueError("the script failed validation:\n  chapters is missing or not a list of {title, beats}")
    errors, warnings, bad = _checked(edl)
    for attempt in range(MAX_REPAIRS):
        short = schema.WORDS_SOFT[0] - schema.words(edl) if lengthen and not errors else 0
        if budget is None or not (errors or (short > 0 and attempt == 0)):
            break
        asks = errors
        if not errors:
            asks = [f"{schema.words(edl)} words in the narration: add about {short + 60} words "
                    f"({(short + 60) // 24 + 1} new beats) of further detail from the source text"]
        log.append(f"validation (attempt {attempt}): " + "; ".join(asks))
        print(f"[write] {log[-1]}")
        try:
            reply = budget.generate("repair", fill(REPAIR_PROMPT, errors="\n".join(f"- {e}" for e in asks),
                                                   recap=RULES_RECAP, mg=schema.MG_GUIDE, sources=sources_text,
                                                   script=_script_text(edl, full=True)),
                                    want_json=True, temperature=0.3, timeout=300, schema=schema.repair_schema())
        except (llm.LLMError, budgetmod.BudgetError) as e:
            if errors:
                raise
            print(f"[write] could not lengthen the script, keeping it as it is: {str(e)[:200]}")
            break
        new = apply_repair(edl, reply)
        new_errors, new_warnings, new_bad = _checked(new)
        if new_bad < bad:
            edl, errors, warnings, bad = new, new_errors, new_warnings, new_bad
        else:
            print("[write] the repair did not improve the script; keeping the version before it")
    if errors:
        _keep_failed(edl, errors)
        raise ValueError("the script failed validation:\n  " + "\n  ".join(errors))
    return edl, warnings


def _keep_failed(edl: dict, errors: list) -> None:
    """The rejected script, for the workflow to keep as an artifact."""
    folder = os.path.join(WORKDIR, "failed")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "script.json"), "w") as f:
        json.dump({"errors": errors, "edl": edl}, f, indent=1, ensure_ascii=False)


def factcheck(edl: dict, budget, src_text: str, log: list, label: str = "factcheck") -> None:
    """Checks every beat against the sources and applies the rewrites and drops in place."""
    issues = budget.generate(label, fill(CHECK_PROMPT, sources=src_text, script=_script_text(edl)),
                             want_json=True, temperature=0.1, timeout=400, schema=schema.check_schema())
    for line in apply_factcheck(edl, issues.get("issues", []) if isinstance(issues, dict) else issues):
        print(f"[factcheck] {line}")
        log.append(f"factcheck: {line}")


def write(day: str, budget, edl_in: dict = None) -> dict:
    log, sources = [], []
    if edl_in is None:
        topic = pick_topic(budget, day)
        sources = topic["sources"]
        print(f"[write] topic: {topic['topic']}  ({topic['wiki_title']}, {len(sources)} articles)")
        src_text = research.source_block(sources)
        edl = budget.generate("write", fill(WRITE_PROMPT, topic=topic["topic"], angle=topic.get("angle", ""),
                                            wiki_title=topic["wiki_title"], sources=src_text,
                                            templates=registry.describe(), mg=schema.MG_GUIDE),
                              want_json=True, temperature=0.8, timeout=400, schema=schema.script_schema())
        if not isinstance(edl, dict):
            raise ValueError("the model did not return a script object")
        edl["topic"], edl["wiki_title"] = topic["topic"], topic["wiki_title"]
        edl["sources"] = [{"title": s["title"], "url": s["url"]} for s in sources]
        edl, _ = validated(edl, budget, src_text, log, lengthen=True)
        factcheck(edl, budget, src_text, log)
        checked = {b["say"] for b in schema.beats(edl)} | {schema.END_LINE}
        edl, warnings = validated(edl, budget, src_text, log)
        if any(b["say"] not in checked for b in schema.beats(edl)):
            # A repair wrote narration after the fact-check, so it is checked too. No model repair after this one.
            factcheck(edl, budget, src_text, log, "recheck")
            edl, warnings = validated(edl, None, src_text, log)
    else:
        edl = edl_in
        edl, warnings = validated(edl, None, "", log)
    for w in warnings:
        print(f"[write] warning: {w}")
    work = WORKDIR if budget is not None else os.path.join(WORKDIR, "offline")
    edl["photo_log"] = photos.resolve(edl, budget, work)
    for line in edl["photo_log"]:
        print(f"[photos] {line}")
    schema.break_repeats(edl)    # photos that became motion graphics can now match a neighbour
    errors, more = schema.validate(edl)
    if errors:   # a photo fallback can only break the no-repeat rule or the photo floor
        errors = [e for e in errors if "photo beats" not in e]
    if errors:
        _keep_failed(edl, errors)
        raise ValueError("after photo fallbacks the script is invalid:\n  " + "\n  ".join(errors))
    edl.update(date=day, warnings=warnings + more, factcheck_log=log,
               gemini={"calls": budget.log, "ledger_entries": budget.spent} if budget else None)
    return edl


def save(edl: dict, day: str, out_dir: str = None) -> str:
    out_dir = out_dir or history.EDL_DIR
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{day}.json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(edl, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=_date.today().isoformat())
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--edl-in", help="a written EDL: skip the model, validate and resolve photos")
    ap.add_argument("--no-vision", action="store_true", help="with --edl-in: skip the Gemini photo check")
    args = ap.parse_args(argv)
    path = os.path.join(args.out_dir or history.EDL_DIR, f"{args.date}.json")
    if os.path.exists(path):
        print(f"[write] {path} already exists; nothing to do")
        return 0
    if args.edl_in:
        with open(args.edl_in) as f:
            edl_in = json.load(f)
        budget = None if args.no_vision else budgetmod.Budget()
        if budget:
            budget.preflight()
        edl = write(args.date, budget, edl_in)
    else:
        budget = budgetmod.Budget()
        budget.preflight()
        edl = write(args.date, budget)
    print(f"[write] {schema.words(edl)} words, {len(edl['chapters'])} chapters, saved {save(edl, args.date, args.out_dir)}")
    if budget:
        print(f"[write] {budget.summary()}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (budgetmod.BudgetError, ValueError, RuntimeError) as e:
        print(f"::error::explainer script: {e}")
        sys.exit(1)
