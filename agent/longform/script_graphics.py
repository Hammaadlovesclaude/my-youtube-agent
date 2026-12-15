"""
What Gemini is told about every drawable graphic, and how what it sends back is
repaired before motion/data.normalize sees it.

Prompt docs come from EXAMPLES and NEEDS, one entry per kind in motion/catalog.KINDS
(tests fail when a kind is missing). coerce() turns the usual small-model slips into
the shape data.py expects: kind synonyms, a nested "data" key, wrong key names,
strings where lists belong, numbers as text with units, dates in prose.
"""
import datetime as dt
import json
import math
import re

from .motion import catalog as mcatalog, data as mdata

# The graphic is drawn by the editor itself, not asked for in the script.
INTERNAL_KINDS = ("title",)
# Kinds the prompt shape already shows (or that need a photo), so the extra-graphics list skips them.
SHAPE_KINDS = ("table", "stat")

_FUTURE = "FUTURE"   # replaced with a date ahead of today, see example()

EXAMPLES = {
    "versus": {"kind": "versus", "names": ["A20 Pro", "Snapdragon 9 Gen 6"],
               "items": [{"label": "Single-core", "a": "3,920", "b": "3,410", "better": "higher"}]},
    "ranking": {"kind": "ranking", "title": "Fastest charging", "unit": "W",
                "items": [{"name": "OnePlus 15", "value": "120"}, {"name": "Pixel 11 Pro", "value": "45"}]},
    "bars": {"kind": "bars", "title": "Battery life", "unit": "hours",
             "points": [{"label": "S26", "value": "31"}, {"label": "S27", "value": "36"}]},
    "line": {"kind": "line", "title": "Sales", "unit": "million",
             "points": [{"label": "Q1", "value": "6.2"}, {"label": "Q2", "value": "7.1"}, {"label": "Q3", "value": "6.8"}]},
    "share": {"kind": "share", "title": "Market share",
              "items": [{"label": "Apple", "value": "19"}, {"label": "Samsung", "value": "22"}]},
    "gauge": {"kind": "gauge", "label": "Peak brightness", "value": "2,600", "max": "3,000", "unit": "nits"},
    "score": {"kind": "score", "title": "Verdict", "value": "8.6", "max": "10",
              "breakdown": [{"label": "Camera", "value": "9.2"}]},
    "sizes": {"kind": "sizes", "title": "Screen sizes", "unit": "mm",
              "items": [{"label": "S27 Ultra", "w": 78.1, "h": 163.4}, {"label": "Pixel 11", "w": 72, "h": 152}]},
    "timeline": {"kind": "timeline", "title": "Release path",
                 "events": [{"when": "Aug 12", "what": "Invites go out"}, {"when": "Sep 11", "what": "In stores"}]},
    "price": {"kind": "price", "label": "Pixel 11 Pro, 256 GB", "value": "$999", "old": "$1,099"},
    "tiers": {"kind": "tiers", "title": "Storage",
              "items": [{"label": "128 GB", "price": "$799"}, {"label": "256 GB", "price": "$899"}]},
    "proscons": {"kind": "proscons", "title": "Galaxy S27 Ultra",
                 "pros": ["Brighter screen"], "cons": ["Still $1,199"]},
    "list": {"kind": "list", "title": "What is new", "items": ["Titanium frame", "120 Hz display"]},
    "numbers": {"kind": "numbers", "title": "By the numbers",
                "items": [{"value": "200 MP", "label": "main camera"}, {"value": "5,000 mAh", "label": "battery"},
                          {"value": "$1,199", "label": "starting price"}]},
    "specs": {"kind": "specs", "product": "Galaxy S27 Ultra",
              "rows": [["Display", "6.9 in OLED"], ["Chip", "Snapdragon 9 Gen 6"]]},
    "matrix": {"kind": "matrix", "title": "Features", "columns": ["Pixel 11", "S27 Ultra"],
               "rows": [["Satellite SOS", True, False], ["Face unlock", "3D", "2D"]]},
    "before_after": {"kind": "before_after", "title": "Battery",
                     "before": {"label": "Last year", "value": "24 h"}, "after": {"label": "This year", "value": "36 h"}},
    "quote": {"kind": "quote", "text": "exact words said by the source", "source": "Mark Gurman", "role": "Bloomberg"},
    "source": {"kind": "source", "outlet": "Bloomberg", "headline": "headline as published", "date": "Dec 14"},
    "countdown": {"kind": "countdown", "label": "Pixel 11 goes on sale", "date": _FUTURE},
    "meter": {"kind": "meter", "claim": "Samsung drops the S Pen slot", "status": "rumor", "source": "Ice Universe"},
    "regions": {"kind": "regions", "title": "Where it launches",
                "regions": [{"name": "United States", "status": "available"}, {"name": "India", "status": "soon"}]},
    "keyword": {"kind": "keyword", "text": "Thinner", "sub": "7.9 mm, the slimmest iPhone ever"},
    "callouts": {"kind": "callouts", "product": "exact model shown", "image": 2, "say": "...",
                 "callouts": [{"label": "Main camera", "value": "200 MP"}, {"label": "Battery", "value": "5,000 mAh"}]},
    "table": {"kind": "table", "title": "table title", "columns": ["Spec", "Old model", "Rumored"],
              "rows": [["Chip", "M4", "M5"], ["Price", "$599", "$399"]]},
    "stat": {"kind": "stat", "value": "$399", "label": "rumored starting price", "context": "optional short note"},
    "title": {"kind": "title", "title": "The price nobody expected", "kicker": "Next up", "sub": "What changed"},
}

# One short line per kind: the prompt shows it next to the example and a problem report repeats it.
NEEDS = {
    "versus": "names: exactly 2 names; items: 2-5 entries with label/a/b (a and b are numbers as shown text)",
    "ranking": "items: 3-8 entries with name/value (value is a number as shown text)",
    "bars": "points: 2-8 entries with label/value (value is a number)",
    "line": "points: 3-10 entries over time with label/value (value is a number)",
    "share": "items: 2-6 parts with label/value (value is a positive number)",
    "gauge": "value: a number; max and unit are optional",
    "score": "value: a number; max defaults to 10; breakdown is optional label/value entries",
    "sizes": "items: 2-4 entries with label/w/h (width and height as positive numbers), drawn to scale",
    "timeline": "events: 2-6 entries with when/what",
    "price": "value: a price containing a number; old is optional",
    "tiers": "items: 2-4 entries with label/price (price contains a number)",
    "proscons": "pros and cons: 1-5 short strings each (under 8 words)",
    "list": "items: 2-7 short strings",
    "numbers": "items: 3-6 entries with value/label",
    "specs": "product, and rows: 2-8 pairs of [name, value]",
    "matrix": "columns: 1-4 names; rows: 2-7 lists of [feature, one true/false or short text per column]",
    "before_after": "before and after: each an object with label/value",
    "quote": "text: the exact words (8+ characters); source and role are optional",
    "source": "headline is required; outlet and date are optional",
    "countdown": "date: an ISO date YYYY-MM-DD that is today or later; label is optional",
    "meter": "claim, and status: confirmed|reported|rumor; source is optional",
    "regions": "regions: 1-14 entries with name/status (available|soon|no)",
    "keyword": "text: one word of at most 24 characters; sub is optional",
    "callouts": "product (exact model), image or say as for a product, and callouts: 2-5 entries with label/value",
    "table": "columns: 2-4 names; rows: 1-7 lists, each as wide as columns",
    "stat": "value is required; label and context are optional",
    "title": "title is required",
}

# Parenthetical shown next to the example in the prompt (NEEDS minus the long explanations).
NOTES = {
    "versus": "2-5 items", "ranking": "3-8 items", "bars": "2-8 bars", "line": "3-10 points over time",
    "share": "2-6 parts", "sizes": "2-4, drawn to scale", "timeline": "2-6", "price": '"old" optional: shows the change',
    "tiers": "2-4", "proscons": "1-5 each, under 8 words each", "list": "2-7 short items", "numbers": "3-6",
    "specs": "2-8 rows", "matrix": "true/false or short text", "countdown": "ISO date in the future",
    "meter": "status as for claims", "regions": "status: available|soon|no",
    "keyword": "one word of at most 24 characters",
    "callouts": 'labels over a real photo; 2-5; same rules as "product"',
}

SHORT_NOTE = ("Keep every graphic tiny for the vertical screen: 2-4 items, labels of 1-3 words, numbers from the "
              "articles only.")


def example(kind: str) -> dict:
    """The example for a kind, with its date moved ahead of today."""
    ex = json.loads(json.dumps(EXAMPLES.get(kind) or {"kind": kind}))
    if ex.get("date") == _FUTURE:
        ex["date"] = (dt.date.today() + dt.timedelta(days=60)).isoformat()
    return ex


def doc_kinds() -> tuple[str, ...]:
    """Every catalog kind a script can ask for (the shape in the prompt already shows table and stat)."""
    return tuple(k for k in mcatalog.KINDS if k not in INTERNAL_KINDS + SHAPE_KINDS)


def graphics_doc(kinds=None) -> str:
    lines = []
    for k in kinds or doc_kinds():
        note = NOTES.get(k)
        lines.append(" " + json.dumps(example(k)) + (f"   ({note})" if note else ""))
    return "\n".join(lines)


def needs(kind: str) -> str:
    return NEEDS.get(kind, "the fields shown in the example")


def norm(kind: str, v):
    """data.normalize that never raises on whatever Gemini sent."""
    try:
        return mdata.normalize(kind, v) if isinstance(v, dict) else None
    except Exception:  # noqa: BLE001 - odd types inside a visual must not crash the run
        return None


# ------------------------------------------------------------------ kinds ---

KIND_SYNONYMS = {
    "comparison": "versus", "compare": "versus", "vs": "versus", "head_to_head": "versus", "versus_chart": "versus",
    "chart": "bars", "bar": "bars", "bar_chart": "bars", "barchart": "bars", "bar_graph": "bars",
    "column_chart": "bars", "graph": "bars", "histogram": "bars",
    "line_chart": "line", "line_graph": "line", "trend": "line", "trendline": "line", "time_series": "line",
    "pie": "share", "pie_chart": "share", "donut": "share", "donut_chart": "share", "market_share": "share",
    "rank": "ranking", "ranked": "ranking", "rankings": "ranking", "leaderboard": "ranking", "top": "ranking",
    "dial": "gauge", "gauge_chart": "gauge", "speedometer": "gauge",
    "rating": "score", "verdict": "score", "scorecard": "score", "review_score": "score",
    "size": "sizes", "size_comparison": "sizes", "dimensions": "sizes",
    "events": "timeline", "roadmap": "timeline", "schedule": "timeline", "history": "timeline",
    "pricing": "price", "price_tag": "price", "price_drop": "price", "cost": "price",
    "tier": "tiers", "price_tiers": "tiers", "pricing_tiers": "tiers", "storage_tiers": "tiers", "plans": "tiers",
    "pros_cons": "proscons", "pros_and_cons": "proscons", "pro_con": "proscons", "procon": "proscons",
    "bullets": "list", "bullet_list": "list", "bullet_points": "list", "checklist": "list", "highlights": "list",
    "features": "list",
    "stats": "numbers", "figures": "numbers", "key_numbers": "numbers", "by_the_numbers": "numbers",
    "numbers_grid": "numbers",
    "spec": "specs", "spec_sheet": "specs", "specsheet": "specs", "specifications": "specs",
    "feature_matrix": "matrix", "comparison_matrix": "matrix", "checkmarks": "matrix", "feature_table": "matrix",
    "beforeafter": "before_after", "change": "before_after", "improvement": "before_after", "upgrade": "before_after",
    "pullquote": "quote", "pull_quote": "quote", "quote_card": "quote", "quotation": "quote",
    "headline": "source", "article": "source", "source_card": "source", "news": "source", "citation": "source",
    "count_down": "countdown", "countdown_timer": "countdown", "release_date": "countdown", "launch_date": "countdown",
    "date": "countdown",
    "rumor_meter": "meter", "rumour_meter": "meter", "rumor": "meter", "rumour": "meter", "claim": "meter",
    "confidence": "meter", "certainty": "meter",
    "map": "regions", "world_map": "regions", "availability": "regions", "region": "regions", "countries": "regions",
    "markets": "regions",
    "word": "keyword", "key_word": "keyword", "slam": "keyword", "big_word": "keyword",
    "callout": "callouts", "annotations": "callouts", "annotated_photo": "callouts", "photo_callouts": "callouts",
    "number": "stat", "big_number": "stat", "big_stat": "stat", "statistic": "stat", "metric": "stat", "kpi": "stat",
    "spec_table": "table", "comparison_table": "table", "grid": "table",
    "broll": "stock", "b_roll": "stock", "footage": "stock", "stock_footage": "stock", "video": "stock",
    "rendered": "concept", "render": "concept",
}

# Telltale fields, for a visual with no kind (or one nobody knows).
_SIGNATURES = (("columns", "rows", "table"), ("names", "items", "versus"), ("pros", "cons", "proscons"),
               ("before", "after", "before_after"), ("events", None, "timeline"), ("regions", None, "regions"),
               ("callouts", None, "callouts"), ("claim", "status", "meter"), ("breakdown", None, "score"),
               ("points", None, "bars"))

BASE_KINDS = ("product", "concept", "stock")


def canonical_kind(v: dict):
    """The kind a visual means, or None when nobody can tell."""
    raw = v.get("kind") or v.get("type") or v.get("graphic") or v.get("visual")
    k = re.sub(r"[\s\-/]+", "_", str(raw or "").strip().lower())
    if k in mcatalog.KINDS or k in BASE_KINDS:
        return k
    k = KIND_SYNONYMS.get(k) or KIND_SYNONYMS.get(k.rstrip("s")) or (k.rstrip("s") if k.rstrip("s") in mcatalog.KINDS else None)
    if k:
        return k
    for a, b, kind in _SIGNATURES:
        if v.get(a) and (b is None or v.get(b)) and kind in mcatalog.KINDS:
            return kind
    return None


# ----------------------------------------------------------------- values ---

_WRAPPERS = ("data", "spec", "content", "fields", "graphic", "props", "payload", "config", "params")
_EMPTY = (None, "", [], {})


def _unwrap(v: dict) -> dict:
    """{"kind": "bars", "data": {"points": [...]}} -> {"kind": "bars", "points": [...]}"""
    v = dict(v)
    for _ in range(2):
        key = next((k for k in _WRAPPERS if isinstance(v.get(k), dict)), None)
        if key is None:
            break
        inner = v.pop(key)
        v = {**inner, **v}
    return v


def _text(x, group=False) -> str:
    """What Gemini wrote as a plain string; numbers become shown text."""
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int, float)):
        if isinstance(x, float) and not math.isfinite(x):
            return ""
        x = int(x) if float(x).is_integer() else x
        return f"{x:,}" if group else str(x)
    if isinstance(x, dict):
        for k in ("value", "amount", "text", "label", "name", "title"):
            if x.get(k) not in _EMPTY:
                return _text(x[k], group)
        return next((_text(i, group) for i in x.values() if isinstance(i, (str, int, float))), "")
    if isinstance(x, (list, tuple)):
        return _text(x[0], group) if x else ""
    return "" if x is None else str(x).strip()


def _pick(row: dict, field: str, aliases=()):
    for k in (field, *aliases):
        if row.get(k) not in _EMPTY:
            return row.pop(k)
    row.pop(field, None)
    return None


def _json_or(x):
    if isinstance(x, str) and x.strip()[:1] in ("[", "{"):
        try:
            return json.loads(x)
        except ValueError:
            pass
    return x


def _lines(x: str) -> list[str]:
    return [p.strip() for p in re.split(r"[\n;|]+|\s[•·▪●]\s|^[•·▪●-]\s*", x, flags=re.M) if p.strip()]


def _strings(x) -> list[str]:
    x = _json_or(x)
    if isinstance(x, str):
        parts = _lines(x)
        if len(parts) == 1 and ", " in parts[0]:
            bits = [b.strip() for b in parts[0].split(", ") if b.strip()]
            parts = bits if all(len(b) <= 40 for b in bits) else parts
        x = parts
    if isinstance(x, dict):
        x = [k if i in _EMPTY or isinstance(i, (list, dict)) else f"{k}: {i}" for k, i in x.items()]
    out = []
    for i in x if isinstance(x, (list, tuple)) else []:
        if isinstance(i, dict):
            i = next((i[k] for k in ("text", "label", "name", "title", "item", "point", "value", "description")
                      if i.get(k) not in _EMPTY), None)
        elif isinstance(i, (list, tuple)):
            i = ", ".join(_text(j) for j in i)
        t = re.sub(r"^\s*(?:\d+[.)]|[-•*])\s+", "", _text(i)).strip()
        if t:
            out.append(t)
    return out


def _listify(x, first: str) -> list:
    """Any shape of 'a list of things' -> a list. A mapping becomes [name, value] pairs."""
    x = _json_or(x)
    if x in _EMPTY:
        return []
    if isinstance(x, str):
        return _lines(x)
    if isinstance(x, dict):
        if first in x or "value" in x or "label" in x:
            return [x]
        return [[k, i] if not isinstance(i, dict) else {first: k, **i} for k, i in x.items()]
    return list(x) if isinstance(x, (list, tuple)) else []


_SPLIT = re.compile(r"\s*(?:[:|=]|\s[-–—]\s)\s*")
_TRAIL = re.compile(r"^(.*\D)\s+((?:[$€£]\s?)?-?\d[\d,.]*\s?[A-Za-z%]{0,6})$")


def _as_row(r, names: list[str]):
    """One record -> dict. [a, b] zips onto the field names; 'Name: 12' splits on the colon."""
    r = _json_or(r)
    if isinstance(r, dict):
        return dict(r)
    if isinstance(r, (list, tuple)):
        return {n: i for n, i in zip(names, r) if i not in _EMPTY}
    if isinstance(r, (int, float)) and not isinstance(r, bool):
        return {names[0]: r}
    if isinstance(r, str) and r.strip():
        if len(names) > 1:
            parts = _SPLIT.split(r.strip(), maxsplit=len(names) - 1)
            if len(parts) == 1 and (m := _TRAIL.match(r.strip())):
                parts = list(m.groups())
            return dict(zip(names, parts))
        return {names[0]: r.strip()}
    return None


def _records(v: dict, container: str, aliases: tuple, fields: tuple, grouped=("value", "a", "b", "price")):
    """v[container] = list of dicts holding exactly the canonical fields, whatever names Gemini used."""
    names = [f for f, _ in fields]
    out = []
    for r in _listify(_pick(v, container, aliases), names[0]):
        r = _as_row(r, names)
        if not r:
            continue
        row = {}
        for f, al in fields:
            x = _pick(r, f, al)
            if x is not None:
                row[f] = x if f in ("w", "h") else _text(x, group=f in grouped)
        for k, x in r.items():
            row.setdefault(k, x)
        out.append(row)
    v[container] = out


_VALUE = ("val", "amount", "score", "number", "figure", "count", "result", "stat", "metric")
_LABEL = ("label", "name", "model", "product", "device", "title", "phone", "brand", "company", "category")


def _to_status(x, table: tuple, default=None):
    t = _text(x).lower()
    for needle, out in table:
        if (t == needle) if needle in ("no", "none", "now", "yes", "true", "false") else (needle in t):
            return out
    return default


_CLAIM_STATUS = (("unconfirm", "rumor"), ("unverif", "rumor"), ("rumo", "rumor"), ("leak", "rumor"),
                 ("specul", "rumor"), ("alleg", "rumor"), ("whisper", "rumor"), ("confirm", "confirmed"),
                 ("official", "confirmed"), ("announc", "confirmed"), ("report", "reported"),
                 ("credible", "reported"), ("likely", "reported"))
_REGION_STATUS = (("unavail", "no"), ("not ", "no"), ("no", "no"), ("false", "no"), ("none", "no"), ("coming", "soon"),
                  ("later", "soon"), ("soon", "soon"), ("plan", "soon"), ("upcoming", "soon"), ("tbd", "soon"),
                  ("expected", "soon"), ("avail", "available"), ("launch", "available"), ("live", "available"),
                  ("yes", "available"), ("true", "available"), ("on sale", "available"), ("now", "available"))


def claim_status(x):
    """confirmed / reported / rumor from whatever word was used, or None."""
    return _to_status(x, _CLAIM_STATUS)


_DATES = ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%d %B, %Y",
          "%m/%d/%Y", "%Y/%m/%d")
_DATES_NO_YEAR = ("%B %d", "%b %d", "%d %B", "%d %b")


def iso_date(x):
    """'Sep 11, 2027' / '11th September 2027' / 'Sep 11' -> '2027-09-11' (no year: the next such day), or None."""
    t = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", _text(x), flags=re.I)
    t = re.sub(r"(?<=[A-Za-z])\.", "", t.replace("Sept", "Sep")).strip(" ,")
    t = re.sub(r"^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+", "", t, flags=re.I)
    if re.match(r"\d{4}-\d{2}-\d{2}", t):
        t = t[:10]
    for f in _DATES:
        try:
            return dt.datetime.strptime(t, f).date().isoformat()
        except ValueError:
            pass
    today = dt.date.today()
    for f in _DATES_NO_YEAR:
        for year in (today.year, today.year + 1):
            try:
                day = dt.datetime.strptime(f"{t} {year}", f + " %Y").date()
            except ValueError:
                continue
            if day >= today:
                return day.isoformat()
    return None


# --------------------------------------------------------------- per kind ---

def _unit_tail(v):
    if "unit" in v:
        v["unit"] = _text(v["unit"])


def _c_versus(v):
    names = _pick(v, "names", ("products", "entities", "contenders", "models", "devices", "sides", "competitors",
                               "columns", "headers", "labels"))
    names = _json_or(names)
    if isinstance(names, str):
        names = [n.strip() for n in re.split(r"\s+(?:vs\.?|versus|and|v)\s+|\s*/\s*|\s*,\s*|\s*\|\s*", names) if n.strip()]
    names = [_text(n) for n in names] if isinstance(names, list) else []
    names = [n for n in names if n]
    if len(names) < 2:
        names = [_text(v.pop(k, "")) for k in ("a_name", "b_name")] if v.get("a_name") else names
    if len(names) < 2:
        parts = re.split(r"\s+(?:vs\.?|versus)\s+", _text(v.get("title")), flags=re.I)
        names = [p.strip() for p in parts if p.strip()] if len(parts) == 2 else names
    v["names"] = names[:2]
    raw = _listify(_pick(v, "items", ("comparisons", "comparison", "rows", "metrics", "stats", "data", "specs", "values")),
                   "label")
    if len(names) >= 2:     # rows keyed by the product names instead of a/b
        for n, r in enumerate(raw):
            if isinstance(r, dict) and "a" not in r:
                low = {str(k).lower(): k for k in r}
                ka, kb = low.get(names[0].lower()), low.get(names[1].lower())
                if ka and kb:
                    raw[n] = {**{k: x for k, x in r.items() if k not in (ka, kb)}, "a": r[ka], "b": r[kb]}
    v["items"] = raw
    _records(v, "items", (), (("label", ("name", "metric", "spec", "category", "title")),
                              ("a", ("value_a", "a_value", "valueA", "left", "first", "v1")),
                              ("b", ("value_b", "b_value", "valueB", "right", "second", "v2"))))
    for r in v["items"]:
        if "unit" in r:
            r["unit"] = _text(r["unit"])
        if r.get("better") not in ("higher", "lower"):
            low = _text(r.get("better")).lower()
            r["better"] = "higher" if low.startswith(("high", "more", "bigger")) else "lower" if low.startswith(("low", "less")) else None


def _c_ranking(v):
    _records(v, "items", ("data", "entries", "ranking", "rankings", "list", "results", "values", "models", "devices"),
             (("name", _LABEL), ("value", _VALUE)))
    _unit_tail(v)
    if v.get("highlight") not in _EMPTY:
        v["highlight"] = _text(v["highlight"])


def _c_points(v):
    _records(v, "points", ("items", "data", "values", "series", "bars", "entries", "datapoints", "columns"),
             (("label", ("name", "x", "period", "month", "year", "date", "quarter", "model") + _LABEL[4:]),
              ("value", _VALUE + ("y",))))
    _unit_tail(v)


def _c_share(v):
    _records(v, "items", ("parts", "slices", "segments", "shares", "data", "values", "entries", "sections"),
             (("label", _LABEL), ("value", ("percent", "percentage", "share", "pct") + _VALUE)))


def _c_gauge(v):
    for f, al in (("value", ("val", "amount", "current", "reading", "number", "score")),
                  ("max", ("maximum", "limit", "total", "out_of", "scale", "of", "top")),
                  ("label", ("name", "metric", "subtitle")), ("unit", ("units",))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x, group=f in ("value", "max"))


def _c_score(v):
    for f, al in (("value", ("score", "rating", "total", "overall", "verdict", "val")),
                  ("max", ("maximum", "out_of", "outof", "scale", "of", "top"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x)
    _records(v, "breakdown", ("categories", "scores", "items", "parts", "ratings", "subscores", "components", "details"),
             (("label", _LABEL), ("value", ("score", "rating") + _VALUE)))


def _c_sizes(v):
    _records(v, "items", ("devices", "phones", "models", "data", "sizes", "entries"),
             (("label", _LABEL), ("w", ("width", "x")), ("h", ("height", "y"))))
    _unit_tail(v)


def _c_timeline(v):
    _records(v, "events", ("items", "steps", "milestones", "timeline", "entries", "data", "dates"),
             (("when", ("date", "time", "year", "month", "day", "label", "period")),
              ("what", ("event", "description", "text", "title", "name", "label", "detail"))))


def _c_price(v):
    for f, al in (("value", ("price", "amount", "cost", "now", "new", "current", "new_price")),
                  ("old", ("was", "previous", "old_price", "before", "original", "from", "last_price")),
                  ("label", ("name", "product", "item", "model", "device"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x, group=f != "label")


def _c_tiers(v):
    _records(v, "items", ("tiers", "options", "plans", "variants", "prices", "data", "entries", "storage"),
             (("label", ("name", "storage", "tier", "capacity", "plan", "option", "size")),
              ("price", ("value", "cost", "amount")), ("note", ("description", "detail", "notes"))))


def _c_proscons(v):
    v["pros"] = _strings(_pick(v, "pros", ("positives", "advantages", "good", "upsides", "strengths", "plus", "pluses")))
    v["cons"] = _strings(_pick(v, "cons", ("negatives", "disadvantages", "bad", "downsides", "weaknesses", "minus", "minuses")))


def _c_list(v):
    v["items"] = _strings(_pick(v, "items", ("bullets", "points", "entries", "list", "features", "steps", "highlights",
                                             "data", "values", "changes")))


def _c_numbers(v):
    _records(v, "items", ("stats", "numbers", "figures", "data", "entries", "values", "facts"),
             (("value", ("number", "stat", "figure", "amount", "val")),
              ("label", ("name", "caption", "description", "title", "text", "metric"))), grouped=("value",))


def _c_specs(v):
    rows = []
    for r in _listify(_pick(v, "rows", ("specs", "items", "specifications", "data", "features", "details", "table")), "label"):
        r = _json_or(r)
        if isinstance(r, dict):
            k = next((x for x in ("label", "name", "spec", "feature", "key", "attribute", "title") if r.get(x) not in _EMPTY), None)
            x = next((y for y in ("value", "val", "detail", "description", "text") if r.get(y) not in _EMPTY), None)
            r = [r[k], r[x]] if k and x else None
        elif isinstance(r, str):
            r = _SPLIT.split(r.strip(), maxsplit=1)
        if isinstance(r, (list, tuple)) and len(r) >= 2:
            rows.append([_text(r[0]), _text(r[1], group=True)])
    v["rows"] = rows
    p = _pick(v, "product", ("name", "title", "model", "device"))
    if p is not None:
        v["product"] = _text(p)


def _cell(x):
    if isinstance(x, bool) or x is None:
        return bool(x)
    t = _text(x)
    low = t.lower()
    return True if low in ("yes", "true", "y", "✓", "✔", "supported") else False if low in ("no", "false", "n", "✗", "✘", "x", "-", "none") else t


def _c_matrix(v):
    cols = _pick(v, "columns", ("products", "headers", "models", "devices", "names", "cols"))
    cols = [_text(c) for c in _json_or(cols)] if isinstance(_json_or(cols), list) else []
    cols = [c for c in cols if c]
    rows = []
    for r in _listify(_pick(v, "rows", ("items", "data", "features", "matrix", "entries")), "feature"):
        r = _json_or(r)
        if isinstance(r, dict):
            r = dict(r)
            name = _pick(r, "feature", ("label", "name", "title", "capability", "spec"))
            cells = _pick(r, "values", ("cells", "support", "results", "columns", "checks"))
            if isinstance(cells, dict):
                cells = list(cells.values())
            if not isinstance(cells, list):
                cells = [r[c] for c in cols if c in r] or [x for x in r.values() if not isinstance(x, (dict, list))]
            r = [name, *cells]
        elif isinstance(r, str):
            r = [p for p in re.split(r"\s*[|:,]\s*", r) if p]
        if not isinstance(r, (list, tuple)) or not r or not _text(r[0]):
            continue
        cells = [_cell(x) for x in r[1:len(cols) + 1]]
        cells += ["n/a"] * (len(cols) - len(cells))
        rows.append([_text(r[0])] + cells)
    v["columns"], v["rows"] = cols[:4], rows


def _c_table(v):
    cols = _pick(v, "columns", ("headers", "cols", "header", "heading", "headings"))
    cols = _json_or(cols)
    rows = [_json_or(r) for r in _listify(_pick(v, "rows", ("data", "items", "body", "values")), "label")]
    if not isinstance(cols, list) and rows and all(isinstance(r, dict) for r in rows):
        cols = list(rows[0])
    cols = [_text(c) for c in cols] if isinstance(cols, list) else []
    out = []
    for r in rows:
        if isinstance(r, dict):
            r = [r.get(c, r.get(c.lower(), "")) for c in cols]
        elif isinstance(r, str):
            r = [c.strip() for c in r.split("|")]
        if isinstance(r, (list, tuple)):
            cells = [_text(c) for c in r][:len(cols)]
            out.append(cells + [""] * (len(cols) - len(cells)))
    v["columns"], v["rows"] = cols[:4], [r[:4] for r in out[:7]]


def _c_before_after(v):
    for side, other, al in (("before", "after", ("old", "then", "previous", "last_year", "from", "was", "start")),
                            ("after", "before", ("new", "now", "current", "this_year", "to", "is", "end"))):
        x = _json_or(_pick(v, side, al))
        if x is None:
            lab, val = v.pop(f"{side}_label", None), v.pop(f"{side}_value", None)
            x = {"label": lab, "value": val} if val is not None else None
        if isinstance(x, (str, int, float)) and not isinstance(x, bool):
            x = {"value": x}
        if isinstance(x, dict):
            x = dict(x)
            val, lab = _pick(x, "value", ("val", "amount", "number", "text", "stat")), _pick(x, "label", ("name", "title", "caption"))
            v[side] = {"label": _text(lab) or side.capitalize(), "value": _text(val)}
        else:
            v.pop(side, None)


def _c_quote(v):
    t = _pick(v, "text", ("quote", "content", "said", "words", "statement", "message", "body"))
    v["text"] = _text(t).strip("\"'“”‘’ ") if t is not None else ""
    for f, al in (("source", ("author", "speaker", "name", "person", "by", "who")),
                  ("role", ("outlet", "org", "organization", "publication", "company", "position", "title"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x)


def _c_source(v):
    for f, al in (("headline", ("title", "text", "article", "story", "claim", "name")),
                  ("outlet", ("publication", "source", "site", "publisher", "media")),
                  ("date", ("published", "published_at", "when", "day"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x)


def _c_countdown(v):
    d = _pick(v, "date", ("release_date", "on_sale", "when", "launch_date", "launch", "release", "event_date", "day", "target"))
    lab = _pick(v, "label", ("title", "event", "name", "text", "description"))
    iso = iso_date(d) if d is not None else None
    if lab is not None:
        v["label"] = _text(lab)
    if iso:
        v["date"] = iso
    elif d is not None:
        v["date"] = _text(d)


def _c_meter(v):
    for f, al in (("claim", ("text", "statement", "rumor", "rumour", "title", "label", "leak", "headline", "description")),
                  ("source", ("outlet", "by", "leaker", "origin", "reporter", "author"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x)
    st = _pick(v, "status", ("rating", "level", "confidence_level", "label_status", "verdict", "state", "certainty"))
    mapped = claim_status(st) if st is not None else None
    if mapped:
        v["status"] = mapped


def _c_regions(v):
    rows = []
    for r in _listify(_pick(v, "regions", ("items", "countries", "markets", "locations", "data", "entries", "areas")), "name"):
        r = _json_or(r)
        if isinstance(r, list) and len(r) >= 2 or isinstance(r, str) and _SPLIT.search(r):
            r = _as_row(r, ["name", "status"])
        elif isinstance(r, str):
            r = {"name": r}
        if isinstance(r, dict):
            r = dict(r)
            name = _pick(r, "name", ("region", "country", "label", "market", "location", "area"))
            st = _pick(r, "status", ("availability", "state", "launch", "available", "launched"))
            if name is not None:
                row = {"name": _text(name)}
                row["status"] = _to_status(st, _REGION_STATUS, "available") if st is not None else "available"
                rows.append(row)
    v["regions"] = rows


def _c_keyword(v):
    t = _pick(v, "text", ("word", "keyword", "title", "label", "headline"))
    sub = _pick(v, "sub", ("subtitle", "caption", "description", "subtext", "detail", "note"))
    t, sub = _text(t), _text(sub)
    if len(t) > 24 and " " in t:
        words, head = t.split(), ""
        while words and len((head + " " + words[0]).strip()) <= 24:
            head = (head + " " + words.pop(0)).strip()
        if head:
            t, sub = head, (" ".join(words) + (" " + sub if sub else "")).strip()
    v["text"], v["sub"] = t, sub


def _c_callouts(v):
    _records(v, "callouts", ("items", "specs", "labels", "features", "points", "data", "entries", "annotations"),
             (("label", ("name", "title", "spec", "feature")), ("value", ("spec", "text", "number", "amount", "val"))),
             grouped=())
    p = _pick(v, "product", ("title", "name", "model", "device"))
    if p is not None:
        v["product"] = _text(p)


def _c_stat(v):
    for f, al in (("value", ("number", "stat", "figure", "amount", "val", "price", "statistic")),
                  ("label", ("name", "title", "caption", "description", "metric")),
                  ("context", ("note", "sub", "detail", "subtitle", "text"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x, group=f == "value")


def _c_title(v):
    for f, al in (("title", ("text", "headline", "name", "heading")), ("kicker", ("label", "eyebrow")), ("sub", ("subtitle", "description"))):
        x = _pick(v, f, al)
        if x is not None:
            v[f] = _text(x)


COERCERS = {"versus": _c_versus, "ranking": _c_ranking, "bars": _c_points, "line": _c_points, "share": _c_share,
            "gauge": _c_gauge, "score": _c_score, "sizes": _c_sizes, "timeline": _c_timeline, "price": _c_price,
            "tiers": _c_tiers, "proscons": _c_proscons, "list": _c_list, "numbers": _c_numbers, "specs": _c_specs,
            "matrix": _c_matrix, "table": _c_table, "before_after": _c_before_after, "quote": _c_quote,
            "source": _c_source, "countdown": _c_countdown, "meter": _c_meter, "regions": _c_regions,
            "keyword": _c_keyword, "callouts": _c_callouts, "stat": _c_stat, "title": _c_title}


def fix(kind: str, v: dict):
    """(coerced visual, data.normalize result or None). A nested "data" key is merged up first; if that leaves
    nothing drawable, the visual is tried as sent (the "data" key may itself hold the list)."""
    first = coerce(kind, v)
    clean = norm(kind, first)
    if clean is None and any(isinstance(v.get(k), dict) for k in _WRAPPERS):
        second = coerce(kind, v, unwrap=False)
        clean2 = norm(kind, second)
        if clean2 is not None:
            return second, clean2
    return first, clean


def coerce(kind: str, v: dict, unwrap: bool = True) -> dict:
    """A copy of visual v in the shape data.normalize expects. Never raises; unfixable stays unfixable."""
    out = _unwrap(v) if unwrap else dict(v)
    out["kind"] = kind
    out.pop("type", None)
    fn = COERCERS.get(kind)
    if fn:
        try:
            fn(out)
        except Exception:  # noqa: BLE001 - leave what could not be fixed for normalize to judge
            out = {**(_unwrap(v) if unwrap else v), "kind": kind}
    for k in ("title", "label", "say"):
        if k in out and not isinstance(out[k], str) and out[k] not in _EMPTY:
            out[k] = _text(out[k])
    return out
