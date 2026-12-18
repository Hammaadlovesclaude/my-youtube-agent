"""Writes one explainer EDL: topic -> Wikipedia research -> script -> fact-check -> photos -> JSON file.

  python -m agent.explainer.write --date 2026-12-19            # content/explainer/2026-12-19.json
  python -m agent.explainer.write --date D --edl-in draft.json # skip the model: validate + resolve photos only

Gemini calls: 1 topic pick, 1 script, 1 fact-check, up to 2 repairs, 2-4 batched photo checks
(budget.py). Every fact has to come from the fetched Wikipedia text.
"""
import argparse
import json
import os
import sys
from datetime import date as _date

from ..longform import focus
from . import budget as budgetmod, history, photos, research, schema
from .blender import registry

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
MAX_REPAIRS = 2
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

REPAIR_PROMPT = """This video script (JSON) failed validation. Fix ONLY what the errors say and return the COMPLETE
corrected JSON object, nothing else. Keep the facts, the order and the voice. Do not add facts that are not in the
source text; when you add narration keep it to what the script already says.

ERRORS
<<errors>>

RULES RECAP: <<recap>>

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


def _script_text(edl: dict) -> str:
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


def validated(edl: dict, budget, sources_text: str, log: list) -> tuple[dict, list[str]]:
    """normalize + validate, spending up to MAX_REPAIRS model calls on fixes. Raises with every error if still bad."""
    for attempt in range(MAX_REPAIRS + 1):
        schema.normalize(edl)
        errors, warnings = schema.validate(edl)
        if not errors:
            return edl, warnings
        log.append(f"validation (attempt {attempt}): " + "; ".join(errors))
        if attempt == MAX_REPAIRS or budget is None:
            raise ValueError("the script failed validation:\n  " + "\n  ".join(errors))
        keep = {k: edl[k] for k in ("topic", "wiki_title", "sources") if k in edl}
        edl = budget.generate("repair", fill(REPAIR_PROMPT, errors="\n".join(f"- {e}" for e in errors),
                                             recap=RULES_RECAP, sources=sources_text,
                                             script=json.dumps(edl, ensure_ascii=False)),
                              want_json=True, temperature=0.3, timeout=300)
        edl.update(keep)     # the fetched sources are ours, not the model's to rewrite
    raise AssertionError("unreachable")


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
                              want_json=True, temperature=0.8, timeout=400)
        edl["topic"], edl["wiki_title"] = topic["topic"], topic["wiki_title"]
        edl["sources"] = [{"title": s["title"], "url": s["url"]} for s in sources]
        edl, _ = validated(edl, budget, src_text, log)
        issues = budget.generate("factcheck", fill(CHECK_PROMPT, sources=src_text, script=_script_text(edl)),
                                 want_json=True, temperature=0.1, timeout=400)
        changes = apply_factcheck(edl, issues.get("issues", []) if isinstance(issues, dict) else issues)
        for line in changes:
            print(f"[factcheck] {line}")
        log += [f"factcheck: {c}" for c in changes]
        edl, warnings = validated(edl, budget, src_text, log)
    else:
        edl = edl_in
        edl, warnings = validated(edl, None, "", log)
    for w in warnings:
        print(f"[write] warning: {w}")
    work = WORKDIR if budget is not None else os.path.join(WORKDIR, "offline")
    edl["photo_log"] = photos.resolve(edl, budget, work)
    for line in edl["photo_log"]:
        print(f"[photos] {line}")
    errors, more = schema.validate(edl)
    if errors:   # a photo fallback can only break the no-repeat rule or the photo floor
        errors = [e for e in errors if "photo beats" not in e]
    if errors:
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
