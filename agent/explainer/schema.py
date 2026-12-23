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

# Outside this the video is too short or too long. The format is 6-9 minutes; the first two uploads ran 0.504 and
# 0.525 s per word (1027 words = 517.8 s, 1103 = 579.4 s), so 715 words is 6 minutes. It was 750, on the wrong
# assumption that this was 5 minutes. Scripts under WORDS_SOFT are still sent back once to be made longer.
WORDS_HARD = (715, 1400)
WORDS_SOFT = (950, 1300)      # outside this: a warning
CHAPTERS = (7, 10)
PHOTO_MIN_BEATS = 5           # fewer photo beats than this fails the EDL
PHOTO_WARN_SHARE = 0.20
PHOTO_TARGET_SHARE = 1 / 3
BLENDER_SHARE = (0.08, 0.22)  # warning band around ~15%
BLENDER_MAX_BEATS = 8         # 3D shots are the slow part on the 8 GB Air
MAX_AUTO_FIX_SHARE = 0.15     # more broken beats than this patched by repair_structure is a bad script, not a slip
REPEAT_SHARE = 0.6            # shared words that make two beats the same beat
END_LINE = "Thanks for watching."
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
FALLBACK_KINDS = ("big_number", "date_stamp", "headline", "title_card", "code_typing")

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
    if key == "unit" and v == "":
        return None                                      # the renderer draws plain numbers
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


def visual_problems(v) -> list[str]:
    """What is wrong with one visual, on its own."""
    if not isinstance(v, dict):
        return ["the visual is missing"]
    t = v.get("type")
    if t == "mg":
        spec = MG_KINDS.get(v.get("kind"))
        if spec is None:
            return [f"unknown motion graphic kind {v.get('kind')!r}"]
        out = [f"{v['kind']} needs {key!r}" if key not in v else _check_value(v["kind"], key, typ, v[key])
               for key, typ in spec.items()]
        return [p for p in out if p]
    if t == "photo":
        q = v.get("query")
        if not _is_str(q):
            return ["a photo beat needs a query"]
        if len(q.split()) < 2 or q.strip().lower() in GENERIC_QUERIES:
            return [f"photo query {q!r} is too generic; name the real thing, person or place"]
        return []
    if t == "blender":
        return list(registry.check_params(v.get("template"), v.get("params", {})))
    return [f"unknown visual type {t!r}"]


def _tidy_visual(v: dict, say: str) -> None:
    """Accepts harmless variants of a right answer: numbers written as strings, strings given as numbers, and a missing
    caption, which is filled from the beat's own words."""
    def num(x):
        if isinstance(x, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", x.strip().replace(",", "")):
            f = float(x.replace(",", ""))
            return int(f) if f.is_integer() else f
        return x
    for key, typ in MG_KINDS.get(v.get("kind"), {}).items():
        if key in ("label", "sub") and not v.get(key):
            v[key] = _cut(say, 7)
        elif key == "unit" and not v.get(key):
            v[key] = ""
        x = v.get(key)
        if typ in ("int", "num"):
            v[key] = num(x) if key in v else None
            if typ == "int" and isinstance(v[key], float) and v[key].is_integer():
                v[key] = int(v[key])
            if v[key] is None:
                del v[key]
        elif typ == "str" and _is_num(x):
            v[key] = str(x)
        elif typ == "pairs" and isinstance(x, list):
            v[key] = [[str(p[0]), num(p[1])] if isinstance(p, list) and len(p) == 2 else p for p in x]


_SHARE = re.compile(r"%|per ?cent|share|fraction|half|third|quarter|majority|proportion|portion", re.I)


def repair_structure(edl: dict) -> None:
    """Mends small slips in the script's structure without a model call, using only what the script already says: a
    beat with no usable visual gets a graphic of its own words, a beat with nothing to say goes, and the ending gets
    its recap (of the chapter titles) and end card. Every mended beat is marked "auto"; validate() fails a script with
    too many of them. Nothing here changes or adds a factual claim."""
    chapters = edl.get("chapters")
    if not isinstance(chapters, list):
        return
    for ch in chapters:
        if not isinstance(ch, dict) or not isinstance(ch.get("beats"), list):
            return                                       # validate() reports it
    dropped = 0
    for ch in chapters:
        rows = []
        for b in ch["beats"]:
            v = b.get("visual") if isinstance(b, dict) else None
            if isinstance(v, dict) and v.get("kind") == "end_card":
                v["type"] = "mg"
                if not _is_str(b.get("say")):            # the model often leaves the closing card silent
                    b["say"] = END_LINE
            if not isinstance(b, dict) or not _is_str(b.get("say")):
                dropped += 1
                continue
            rows.append(b)
        ch["beats"] = rows
        if rows and not _is_str(ch.get("title")):
            ch["title"] = " ".join(rows[0]["say"].split()[:4]).rstrip(".,;:")
    if dropped:
        edl["auto_dropped"] = edl.get("auto_dropped", 0) + dropped
    edl["chapters"] = chapters = [ch for ch in chapters if ch["beats"]]
    if not chapters:
        return
    drop_repeated_beats(edl)
    chapters = edl["chapters"]
    flat = beats(edl)
    for i, b in enumerate(flat):
        v = b.get("visual")
        if isinstance(v, dict) and v.get("type") == "mg":
            _tidy_visual(v, b["say"])
        elif isinstance(v, dict) and v.get("type") == "blender" and v.get("template") in registry.TEMPLATES:
            if registry.check_params(v["template"], v.get("params", {})):
                v["params"] = {}                         # the template's own defaults
        problems = visual_problems(v)
        if v and not problems and v.get("kind") == "end_card" and i < len(flat) - 1:
            problems = ["an end card before the end"]
        if v and not problems and v.get("kind") == "donut" and not _SHARE.search(f"{b['say']} {v['label']}"):
            problems = ["a donut for something that is not a share"]
        if problems:
            before, after = (flat[j].get("visual") if 0 <= j < len(flat) else None for j in (i - 1, i + 1))
            b["visual"] = fallback_visual(b["say"], before, after)
            b["auto"] = problems[0]
    if flat[-1]["visual"].get("kind") != "end_card":
        chapters[-1]["beats"].append({"say": END_LINE, "visual": {"type": "mg", "kind": "end_card"}, "auto": "no end card"})
    _merge_stub_chapters(edl)
    _ensure_recap(edl)


def _content_words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3}


def drop_repeated_beats(edl: dict) -> int:
    """Removes a beat that says again what an earlier one said (the small models pad a script this way). Beats of a good
    script share at most 0.41 of their longer words (the first two uploads); the repeats seen shared 0.61-1.0. The last
    chapter may come back to the story."""
    seen, dropped = [], 0
    for ch in edl["chapters"][:-1]:
        rows = []
        for b in ch["beats"]:
            w = _content_words(b["say"])
            if len(w) >= 5 and any(len(w & s) / min(len(w), len(s)) >= REPEAT_SHARE for s in seen):
                dropped += 1
                continue
            if len(w) >= 5:
                seen.append(w)
            rows.append(b)
        ch["beats"] = rows
    if dropped:
        edl["repeats_dropped"] = edl.get("repeats_dropped", 0) + dropped
        edl["chapters"] = [ch for ch in edl["chapters"] if ch["beats"]]
    return dropped


def _merge_stub_chapters(edl: dict) -> None:
    """A chapter of one beat joins the chapter before it while there are chapters to spare."""
    chapters = edl["chapters"]
    i = 1
    while i < len(chapters):
        if len(chapters[i]["beats"]) < 2 and len(chapters) > CHAPTERS[0]:
            chapters[i - 1]["beats"] += chapters.pop(i)["beats"]
        else:
            i += 1


def _ensure_recap(edl: dict) -> None:
    last = edl["chapters"][-1]["beats"]
    if any(b["visual"].get("kind") == "recap" for b in last):
        return
    titles = [" ".join(ch["title"].split()) for ch in edl["chapters"][1:-1] if _is_str(ch.get("title"))]
    if len(titles) < 3:
        return
    if len(titles) > 6:
        titles = [titles[round(k * (len(titles) - 1) / 5)] for k in range(6)]
    photos = sum(b["visual"].get("type") == "photo" for b in beats(edl))
    for b in reversed(last[:-1]):
        if b["visual"].get("type") != "photo" or photos > PHOTO_MIN_BEATS:
            b["visual"] = {"type": "mg", "kind": "recap", "items": titles}
            b["auto"] = "no recap"
            return


def auto_fixed(edl: dict) -> list[int]:
    return [i for i, b in enumerate(beats(edl)) if b.get("auto")]


def break_repeats(edl: dict) -> int:
    """Replaces a visual that repeats its neighbour's kind with a motion graphic built from its own words, so a
    model slip does not fail the night. Photos only while there are photos to spare. Returns how many were changed."""
    bs = beats(edl) if isinstance(edl.get("chapters"), list) else []
    changed = 0
    for i in range(1, len(bs)):
        prev, v = bs[i - 1].get("visual"), bs[i].get("visual")
        if not (isinstance(prev, dict) and isinstance(v, dict)) or visual_key(prev) != visual_key(v):
            continue
        if v.get("type") == "photo" and sum((b.get("visual") or {}).get("type") == "photo" for b in bs) <= PHOTO_MIN_BEATS + 1:
            continue
        after = bs[i + 1].get("visual") if i + 1 < len(bs) else None
        bs[i]["visual"] = fallback_visual(str(bs[i].get("say", "")), prev, after)
        changed += 1
    return changed


def normalize(edl: dict) -> dict:
    """Mends the structure, trims strings, caps the 3D beats, breaks repeated graphics and names every 3D beat's asset ({template}_{n})."""
    repair_structure(edl)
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
                missing = [k for k, ok in (("say", isinstance(b, dict) and _is_str(b.get("say"))),
                                           ("visual", isinstance(b, dict) and isinstance(b.get("visual"), dict))) if not ok]
                errors.append(f"chapter {ci} beat {bi} needs {' and '.join(missing)}")
    if any(" beat " in e and " needs " in e for e in errors):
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
        if t == "photo":
            counts["photo"] += 1
        elif t == "blender":
            counts["blender"] += 1
            uses[v.get("template")] = uses.get(v.get("template"), 0) + 1
        errors += [f"beat {i}: {p}" for p in visual_problems(v)]
    fixed = auto_fixed(edl)
    if len(fixed) + edl.get("auto_dropped", 0) > MAX_AUTO_FIX_SHARE * n:
        errors.append(f"{len(fixed) + edl.get('auto_dropped', 0)} of {n} beats came without a usable visual or narration; "
                      f"give these beats a proper visual: " + ", ".join(f"beat {i} ({flat[i]['auto']})" for i in fixed))
    elif fixed or edl.get("auto_dropped"):
        warnings.append(f"mended without the model: {len(fixed)} visuals, {edl.get('auto_dropped', 0)} empty beats dropped")
    if edl.get("repeats_dropped"):
        warnings.append(f"{edl['repeats_dropped']} beats dropped for repeating an earlier one")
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

_DANGLING = set("a an the of by in on at to for from with and or but as that which was were is are be been into its their "
                "his her than then so while when use".split())
_NUMBER = re.compile(r"(?:[$£€]\s?\d[\d,.]*(?:\s?(?:trillion|billion|million|thousand|percent|%))?|"
                     r"\d[\d,.]*\s?(?:trillion|billion|million|thousand|percent|%))", re.I)
_YEAR = re.compile(r"\b(1[89]\d\d|20[0-3]\d)\b")


def _cut(text: str, n: int) -> str:
    """The first n words, not ending on a small word such as "was a" when something was cut off."""
    ws = text.split()[:n]
    while 3 < len(ws) < len(text.split()) and ws[-1].lower().strip(",;:") in _DANGLING:
        ws.pop()
    return " ".join(ws).rstrip(".,;:- ")


def fallback_candidates(say: str) -> list[dict]:
    """Motion graphics that can stand in for a photo, best first, built only from the beat's own words."""
    out = []
    m = _NUMBER.search(say)
    if m:
        out.append({"type": "mg", "kind": "big_number", "value": m.group(0).strip(),
                    "label": _cut(say, 8)})
    y = _YEAR.search(say)
    if y:
        out.append({"type": "mg", "kind": "date_stamp", "date": y.group(1), "sub": _cut(say, 7)})
    first = re.split(r"(?<=[.!?])\s+", say.strip())[0].rstrip(".")
    clause = first.split(",")[0] if len(first.split(",")[0].split()) >= 3 else first
    short = _cut(clause, 9)
    out.append({"type": "mg", "kind": "headline", "text": short})
    out.append({"type": "mg", "kind": "title_card", "text": short})
    # A third kind that always works: a beat has two neighbours, so two could both be taken.
    ws = short.split()
    out.append({"type": "mg", "kind": "code_typing", "file": "notes.txt",
                "lines": [" ".join(ws[k:k + 4]) for k in range(0, len(ws), 4)]})
    return out


def fallback_visual(say: str, before: dict | None, after: dict | None) -> dict:
    """A motion graphic for a beat whose photo could not be found, different from its neighbours."""
    avoid = {visual_key(v) for v in (before, after) if v}
    cands = fallback_candidates(say)
    for c in cands:
        if visual_key(c) not in avoid:
            return c
    return cands[-1]


# ------------------------------------------------------- shapes for Gemini --
# Enforced by the server (llm.generate schema=), so an answer is always valid JSON with a say and a visual in every
# beat. One flat visual object: one alternative per kind would exceed the server's limits on schema size.

def _obj(props: dict, required: list) -> dict:
    return {"type": "object", "properties": props, "required": required}


_S, _I = {"type": "string"}, {"type": "integer"}
_STRS = {"type": "array", "items": _S}
_MIXED = {"type": ["string", "number"]}
_PAIRS = {"type": "array", "items": {"type": "array", "prefixItems": [_S, {"type": "number"}], "minItems": 2, "maxItems": 2}}


def visual_schema() -> dict:
    return _obj({
        "type": {"type": "string", "enum": ["photo", "blender", "mg"]}, "query": _S,
        "template": {"type": "string", "enum": sorted(registry.TEMPLATES)},
        "params": _obj({"accent": _S, "variant": _I, "seed": _I, "left": _S, "right": _S,
                        "values": {"type": "array", "items": {"type": "number"}}}, []),
        "kind": {"type": "string", "enum": list(MG_KINDS)},
        "value": _MIXED, "label": _S, "text": _S, "by": _S, "date": _S, "sub": _S, "from": _MIXED, "to": _MIXED,
        "total": _I, "out": _S, "in": _S, "unit": _S, "items": _STRS, "survivors": _STRS, "lines": _STRS,
        "data": _PAIRS, "points": _PAIRS}, ["type"])


def script_schema() -> dict:
    beat = _obj({"say": _S, "visual": visual_schema()}, ["say", "visual"])
    chapter = _obj({"title": _S, "beats": {"type": "array", "items": beat}}, ["title", "beats"])
    return _obj({"title": _S, "description_hook": _S, "tags": _STRS,
                 "thumbnail_text": _obj({"lines": _STRS, "number": _S}, ["lines", "number"]),
                 "chapters": {"type": "array", "items": chapter}},
                ["title", "description_hook", "tags", "thumbnail_text", "chapters"])


def repair_schema() -> dict:
    return _obj({
        "changes": {"type": "array", "items": _obj({"i": _I, "say": _S, "visual": visual_schema()}, ["i"])},
        "inserts": {"type": "array", "items": _obj({"after": _I, "say": _S, "visual": visual_schema()},
                                                   ["after", "say", "visual"])},
        "splits": {"type": "array", "items": _obj({"before": _I, "title": _S}, ["before", "title"])},
        "fields": _obj({"title": _S, "description_hook": _S, "tags": _STRS,
                        "thumbnail_text": _obj({"lines": _STRS, "number": _S}, ["lines", "number"])}, [])},
        ["changes", "inserts"])


def check_schema() -> dict:
    issue = _obj({"i": _I, "verdict": {"type": "string", "enum": ["rewrite", "drop"]}, "say": _S,
                  "visual": visual_schema(), "reason": _S}, ["i", "verdict", "reason"])
    return _obj({"issues": {"type": "array", "items": issue}}, ["issues"])
