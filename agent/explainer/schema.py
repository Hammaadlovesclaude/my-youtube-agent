"""The explainer EDL (one JSON file per video): shape, validation and the fallbacks for a photo
that cannot be found.

  {"title", "topic", "wiki_title", "description_hook", "tags": [...], "thumbnail_text":
   {"lines": [2-3 short lines], "number": "big number or date"}, "sources": [{"title", "url"}],
   "chapters": [{"title", "beats": [{"say": "...", "visual": {...}}]}]}

A visual is {"type": "mg", "kind": ...params}, {"type": "photo", "query": ...} (the photo step adds
"asset", "url" and "credit") or {"type": "blender", "template": ..., "params": {...}}.
"""
import re

from .blender import registry

WORDS_HARD = (750, 1400)      # outside this the video is too short or too long (750 words = about 5 minutes)
WORDS_SOFT = (950, 1300)      # outside this: a warning
CHAPTERS = (7, 10)
PHOTO_MIN_BEATS = 5           # fewer photo beats than this fails the EDL
PHOTO_WARN_SHARE = 0.20
PHOTO_TARGET_SHARE = 1 / 3
BLENDER_SHARE = (0.08, 0.22)  # warning band around ~15%
BLENDER_MAX_BEATS = 8         # 3D shots are the slow part on the 8 GB Air
MAX_BEAT_SENTENCES = 3        # 1-2 asked for; 3 is a warning, more is an error

# kind -> {param: type name}. Every key listed is required. Types: str, int, num, strs, pairs.
MG_KINDS = {
    "big_number": {"value": "str", "label": "str"},
    "strike_list": {"items": "strs"},
    "title_card": {"text": "str"},
    "name_cards": {"items": "strs", "sub": "str"},
    "quote": {"text": "str", "by": "str"},
    "date_stamp": {"date": "str", "sub": "str"},
    "word_morph": {"from": "str", "to": "str", "sub": "str"},
    "headline": {"text": "str"},
    "people_grid": {"from": "int", "to": "int"},
    "counter": {"to": "num", "label": "str"},
    "dot_survivors": {"total": "int", "survivors": "strs"},
    "swap": {"out": "str", "in": "str", "label": "str"},
    "code_typing": {"lines": "strs"},
    "flywheel": {"items": "strs"},
    "bars": {"data": "pairs", "unit": "str"},
    "milestones": {"points": "pairs", "unit": "str"},
    "donut": {"value": "num", "label": "str"},
    "recap": {"items": "strs"},
    "end_card": {},
}
LIST_SIZES = {"items": (1, 6), "survivors": (1, 6), "lines": (1, 8), "data": (2, 7), "points": (3, 8)}
FALLBACK_KINDS = ("big_number", "date_stamp", "headline", "title_card")

MG_GUIDE = """\
big_number {value: "$5,000,000,000,000" (a figure written out, with its unit/sign), label: "first company ever, 2025"}
strike_list {items: ["Apple", "Microsoft"]}                        (things that are NOT the answer, 2-4 items)
title_card {text}                                                  (the video title, once, near the start)
name_cards {items: ["Name One", "Name Two"], sub: "their employer"}  (1-4 people)
quote {text: "a real quote that is in the source", by: "Speaker"}
date_stamp {date: "LATE 1992", sub: "the place or event"}
word_morph {from: "invidia", to: "NVIDIA", sub: "Latin: envy"}      (a name's origin)
headline {text: "a short punchy statement"}
people_grid {from: 100, to: 40}                                    (layoffs, headcount: whole numbers)
counter {to: 1000000, label: "units sold in 4 months"}
dot_survivors {total: 70, survivors: ["Winner A", "Winner B"]}      (many competitors, few survived)
swap {out: "Enron", in: "Nvidia", label: "S&P 500, 2001"}
code_typing {lines: ["a few", "lines of code"]}
flywheel {items: ["Step", "Step", "Step", "Step"]}                  (a loop, 3-5 steps)
bars {data: [["2018", 1], ["2021", 2], ["2024", 5]], unit: "M developers"}   (2-7 bars)
milestones {points: [["2023", 1], ["Mar 2024", 2], ["2025", 5]], unit: "$T"}  (3-8 points)
donut {value: 80, label: "market share, 2025"}                      (value 0-100)
recap {items: ["1993  the diner", "1996  the wrong shape"]}         (3-6 lines, the final chapter)
end_card {}                                                        (the very last beat)"""


def _is_str(v):
    return isinstance(v, str) and bool(v.strip())


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_value(kind: str, key: str, typ: str, v) -> str | None:
    where = f"{kind}.{key}"
    if typ == "str":
        return None if _is_str(v) else f"{where} must be a non-empty string"
    if typ == "int":
        return None if isinstance(v, int) and not isinstance(v, bool) else f"{where} must be a whole number"
    if typ == "num":
        return None if _is_num(v) else f"{where} must be a number"
    lo, hi = LIST_SIZES.get(key, (1, 8))
    if not isinstance(v, list) or not lo <= len(v) <= hi:
        return f"{where} must be a list of {lo}-{hi} entries"
    if typ == "strs" and not all(_is_str(x) for x in v):
        return f"{where} entries must be non-empty strings"
    if typ == "pairs" and not all(isinstance(x, list) and len(x) == 2 and _is_str(str(x[0]))
                                  and _is_num(x[1]) for x in v):
        return f'{where} entries must look like ["label", number]'
    return None


def visual_key(v: dict) -> tuple:
    """What counts as "the same visual kind" for the no-repeat rule."""
    t = v.get("type")
    if t == "mg":
        return ("mg", v.get("kind"))
    if t == "blender":
        return ("blender", v.get("template"))
    return (t,)


def sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()])


def words(edl: dict) -> int:
    return sum(len(b["say"].split()) for ch in edl.get("chapters", []) for b in ch.get("beats", []))


def beats(edl: dict) -> list[dict]:
    return [b for ch in edl["chapters"] for b in ch["beats"]]


GENERIC_QUERIES = {"technology", "tech", "computer", "computers", "chip", "chips", "processor", "phone",
                   "smartphone", "company", "business", "office", "people", "city", "data", "internet",
                   "ai", "robot", "future", "money", "logo", "screen", "device", "gadget", "network"}


def cap_blender(edl: dict) -> int:
    """Turns 3D beats past the per-video and per-template limits into motion graphics, so a model that overshoots
    them does not fail the night. Keeps the earliest ones. Returns how many were replaced."""
    bs = beats(edl) if isinstance(edl.get("chapters"), list) else []
    total, per, replaced = 0, {}, 0
    for i, b in enumerate(bs):
        v = b.get("visual")
        if not (isinstance(v, dict) and v.get("type") == "blender"):
            continue
        t = v.get("template")
        if total < BLENDER_MAX_BEATS and per.get(t, 0) < registry.MAX_USES:
            total += 1
            per[t] = per.get(t, 0) + 1
            continue
        before = bs[i - 1].get("visual") if i else None
        after = bs[i + 1].get("visual") if i + 1 < len(bs) else None
        b["visual"] = fallback_visual(str(b.get("say", "")), before, after)
        replaced += 1
    return replaced


def break_repeats(edl: dict) -> int:
    """Replaces a motion graphic that repeats its neighbour's kind with another one built from its own words, so a
    model slip does not fail the night. Photos and 3D are left alone. Returns how many were changed."""
    bs = beats(edl) if isinstance(edl.get("chapters"), list) else []
    changed = 0
    for i in range(1, len(bs)):
        prev, v = bs[i - 1].get("visual"), bs[i].get("visual")
        if not (isinstance(prev, dict) and isinstance(v, dict) and v.get("type") == "mg"):
            continue
        if visual_key(prev) != visual_key(v):
            continue
        after = bs[i + 1].get("visual") if i + 1 < len(bs) else None
        bs[i]["visual"] = fallback_visual(str(bs[i].get("say", "")), prev, after)
        changed += 1
    return changed


def normalize(edl: dict) -> dict:
    """Trims strings, caps the 3D beats, breaks repeated graphics and names every 3D beat's asset ({template}_{n})."""
    cap_blender(edl)
    break_repeats(edl)
    n = {}
    for b in beats(edl) if isinstance(edl.get("chapters"), list) else []:
        if isinstance(b.get("say"), str):
            b["say"] = " ".join(b["say"].split())
        v = b.get("visual")
        if isinstance(v, dict) and v.get("type") == "blender" and registry.TEMPLATES.get(v.get("template")):
            t = v["template"]
            n[t] = n.get(t, 0) + 1
            v.setdefault("params", {})
            v["asset"] = f"{t}_{n[t]}"
        if isinstance(v, dict) and isinstance(v.get("query"), str):
            v["query"] = " ".join(v["query"].split())
    return edl


def validate(edl: dict) -> tuple[list[str], list[str]]:
    """(errors, warnings). Errors block the video; warnings are logged."""
    errors, warnings = [], []
    if not isinstance(edl, dict):
        return ["the EDL is not a JSON object"], []
    title = edl.get("title")
    if not _is_str(title) or len(title) > 100:
        errors.append("title must be a non-empty string of at most 100 characters")
    for key in ("topic", "wiki_title", "description_hook"):
        if not _is_str(edl.get(key)):
            errors.append(f"{key} is missing")
    tags = edl.get("tags")
    if not isinstance(tags, list) or not 3 <= len(tags) <= 20 or not all(_is_str(t) for t in tags):
        errors.append("tags must be a list of 3-20 strings")
    tt = edl.get("thumbnail_text")
    if (not isinstance(tt, dict) or not isinstance(tt.get("lines"), list) or not 2 <= len(tt["lines"]) <= 3
            or not all(_is_str(x) and len(x) <= 18 for x in tt["lines"]) or not _is_str(tt.get("number"))
            or len(tt["number"]) > 24):
        errors.append('thumbnail_text must be {"lines": [2-3 lines of at most 18 characters], '
                      '"number": "a figure or date of at most 24 characters"}')
    src = edl.get("sources")
    if not isinstance(src, list) or not src or not all(isinstance(s, dict) and _is_str(s.get("title"))
                                                       and _is_str(s.get("url")) for s in src):
        errors.append("sources must list the Wikipedia articles used, as {title, url}")
    chapters = edl.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        return errors + ["chapters is missing"], warnings
    if not CHAPTERS[0] <= len(chapters) <= CHAPTERS[1]:
        errors.append(f"{len(chapters)} chapters: need {CHAPTERS[0]}-{CHAPTERS[1]}")
    for ci, ch in enumerate(chapters):
        if not isinstance(ch, dict) or not _is_str(ch.get("title")) or not isinstance(ch.get("beats"), list):
            errors.append(f"chapter {ci} needs a title and a beats list")
            return errors, warnings
        if len(ch["beats"]) < 2:
            errors.append(f"chapter {ci} ({ch['title']!r}) has fewer than 2 beats")
        for bi, b in enumerate(ch["beats"]):
            if (not isinstance(b, dict) or not _is_str(b.get("say")) or not isinstance(b.get("visual"), dict)):
                errors.append(f"chapter {ci} beat {bi} needs say and visual")
                return errors, warnings
    flat = beats(edl)
    n = len(flat)
    wc = words(edl)
    if not WORDS_HARD[0] <= wc <= WORDS_HARD[1]:
        errors.append(f"{wc} words in the narration: need {WORDS_HARD[0]}-{WORDS_HARD[1]} (aim for 1000-1250)")
    elif not WORDS_SOFT[0] <= wc <= WORDS_SOFT[1]:
        warnings.append(f"{wc} words is outside the usual {WORDS_SOFT[0]}-{WORDS_SOFT[1]}")

    counts = {"photo": 0, "blender": 0}
    uses = {}
    for i, b in enumerate(flat):
        s = sentences(b["say"])
        if s > MAX_BEAT_SENTENCES:
            errors.append(f"beat {i}: {s} sentences; a beat is 1-2 sentences")
        elif s > 2:
            warnings.append(f"beat {i}: 3 sentences")
        v = b["visual"]
        t = v.get("type")
        if t == "mg":
            spec = MG_KINDS.get(v.get("kind"))
            if spec is None:
                errors.append(f"beat {i}: unknown motion graphic kind {v.get('kind')!r}")
                continue
            for key, typ in spec.items():
                if key not in v:
                    errors.append(f"beat {i}: {v['kind']} needs {key!r}")
                    continue
                problem = _check_value(v["kind"], key, typ, v[key])
                if problem:
                    errors.append(f"beat {i}: {problem}")
        elif t == "photo":
            counts["photo"] += 1
            q = v.get("query")
            if not _is_str(q):
                errors.append(f"beat {i}: a photo beat needs a query")
            elif len(q.split()) < 2 or q.strip().lower() in GENERIC_QUERIES:
                errors.append(f"beat {i}: photo query {q!r} is too generic; name the real thing, person or place")
        elif t == "blender":
            counts["blender"] += 1
            tpl = v.get("template")
            uses[tpl] = uses.get(tpl, 0) + 1
            errors += [f"beat {i}: {e}" for e in registry.check_params(tpl, v.get("params", {}))]
        else:
            errors.append(f"beat {i}: unknown visual type {t!r}")
    for tpl, k in uses.items():
        if k > registry.MAX_USES:
            errors.append(f"3D template {tpl!r} is used {k} times; at most {registry.MAX_USES}")
    for i in range(1, n):
        if visual_key(flat[i]["visual"]) == visual_key(flat[i - 1]["visual"]):
            errors.append(f"beats {i - 1} and {i} use the same visual kind ({flat[i]['visual'].get('kind') or flat[i]['visual'].get('type')}) twice in a row")

    if counts["photo"] < PHOTO_MIN_BEATS:
        errors.append(f"only {counts['photo']} photo beats; need at least {PHOTO_MIN_BEATS} (aim for about a third)")
    elif counts["photo"] / n < PHOTO_WARN_SHARE:
        warnings.append(f"photos are {counts['photo'] / n:.0%} of beats (aim for about a third)")
    share = counts["blender"] / n
    if counts["blender"] > BLENDER_MAX_BEATS:
        errors.append(f"{counts['blender']} 3D beats; at most {BLENDER_MAX_BEATS}")
    elif not BLENDER_SHARE[0] <= share <= BLENDER_SHARE[1]:
        warnings.append(f"3D beats are {share:.0%} of beats (aim for about 15%, at most 8)")

    last = flat[-1]["visual"]
    if not (last.get("type") == "mg" and last.get("kind") == "end_card"):
        errors.append("the last beat must be the end_card")
    if not any(b["visual"].get("kind") == "recap" for b in chapters[-1]["beats"]):
        errors.append("the final chapter must contain a recap")
    return errors, warnings


# ---------------------------------------------------------------- fallbacks --

_NUMBER = re.compile(r"(?:[$£€]\s?\d[\d,.]*(?:\s?(?:trillion|billion|million|thousand|percent|%))?|"
                     r"\d[\d,.]*\s?(?:trillion|billion|million|thousand|percent|%))", re.I)
_YEAR = re.compile(r"\b(1[89]\d\d|20[0-3]\d)\b")


def fallback_candidates(say: str) -> list[dict]:
    """Motion graphics that can stand in for a photo, best first, built only from the beat's own words."""
    out = []
    m = _NUMBER.search(say)
    if m:
        out.append({"type": "mg", "kind": "big_number", "value": m.group(0).strip(),
                    "label": " ".join(say.split()[:8]).rstrip(".,;")})
    y = _YEAR.search(say)
    if y:
        out.append({"type": "mg", "kind": "date_stamp", "date": y.group(1), "sub": " ".join(say.split()[:7]).rstrip(".,;")})
    first = re.split(r"(?<=[.!?])\s+", say.strip())[0].rstrip(".")
    clause = first.split(",")[0] if len(first.split(",")[0].split()) >= 3 else first
    short = " ".join(clause.split()[:9]).rstrip(",;:- ")
    out.append({"type": "mg", "kind": "headline", "text": short})
    out.append({"type": "mg", "kind": "title_card", "text": short})
    return out


def fallback_visual(say: str, before: dict | None, after: dict | None) -> dict:
    """A motion graphic for a beat whose photo could not be found, different from its neighbours."""
    avoid = {visual_key(v) for v in (before, after) if v}
    cands = fallback_candidates(say)
    for c in cands:
        if visual_key(c) not in avoid:
            return c
    return cands[-1]
