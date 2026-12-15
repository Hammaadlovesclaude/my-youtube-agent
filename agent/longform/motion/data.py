"""
Turns what Gemini wrote for a visual into clean data a template can draw, and
turns graphics into the basic Pillow kinds when Chromium is unavailable.

normalize() is tolerant on purpose: it coerces numbers, trims text, clamps
counts and drops unusable items. It returns None only when the visual has no
usable content at all, so the caller can drop that one visual and keep the chapter.
"""
import re

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def s(x, n=80) -> str:
    return re.sub(r"\s+", " ", str(x if x is not None else "")).strip()[:n]


def num(x):
    """First number in x as a float, or None."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = _NUM.search(str(x or ""))
    return float(m.group(0).replace(",", "")) if m else None


def _list(x, lo, hi):
    return [i for i in x if i not in (None, "", {}, [])][:hi] if isinstance(x, list) and len(x) >= lo else []


def _table(v):
    cols = [s(c, 40) for c in v.get("columns") or []][:4]
    rows = []
    for r in v.get("rows") or []:
        if isinstance(r, list) and len(r) >= len(cols) >= 2:
            rows.append([s(c, 40) for c in r[:len(cols)]])
    if len(cols) < 2 or not rows:
        return None
    better = v.get("better")
    return {"title": s(v.get("title"), 70), "columns": cols, "rows": rows[:7],
            "better": [b if b in ("higher", "lower", "none") else None for b in better][:7] if isinstance(better, list) else None}


def _stat(v):
    if not s(v.get("value")):
        return None
    return {"value": s(v.get("value"), 24), "label": s(v.get("label"), 60), "context": s(v.get("context"), 90)}


def _title(v):
    t = s(v.get("title"), 60)
    return {"title": t, "kicker": s(v.get("kicker") or v.get("label"), 30), "sub": s(v.get("sub"), 70)} if t else None


def _pairs(items, key_a, key_b, lo, hi, **extra):
    out = []
    for i in items if isinstance(items, list) else []:
        if isinstance(i, dict) and num(i.get(key_b)) is not None and s(i.get(key_a)):
            out.append(i)
    return out[:hi] if len(out) >= lo else []


def _versus(v):
    items = []
    for i in v.get("items") or []:
        if isinstance(i, dict) and s(i.get("label")) and num(i.get("a")) is not None and num(i.get("b")) is not None:
            items.append({"label": s(i["label"], 40), "a": s(i["a"], 16), "b": s(i["b"], 16), "unit": s(i.get("unit"), 10),
                          "better": i.get("better") if i.get("better") in ("higher", "lower") else None})
    names = [s(n, 28) for n in v.get("names") or []][:2]
    if not items or len(names) < 2 or any(num(i["a"]) < 0 or num(i["b"]) < 0 for i in items):    # bar pairs cannot show a negative
        return None
    return {"title": s(v.get("title"), 70), "names": names, "items": items[:5]}


def _ranking(v):
    items = [{"name": s(i.get("name") or i.get("label"), 36), "value": s(i.get("value"), 16)} for i in v.get("items") or []
             if isinstance(i, dict) and s(i.get("name") or i.get("label")) and num(i.get("value")) is not None]
    if len(items) < 2 or any(num(i["value"]) < 0 for i in items):      # ranking bars start at zero
        return None
    return {"title": s(v.get("title"), 70), "unit": s(v.get("unit"), 14), "items": items[:8], "highlight": s(v.get("highlight"), 36),
            "order": "asc" if v.get("order") == "asc" else "desc"}


def _points(v):
    pts = [{"label": s(p.get("label") or p.get("name"), 14), "value": s(p.get("value"), 14)} for p in v.get("points") or v.get("items") or []
           if isinstance(p, dict) and num(p.get("value")) is not None]
    return pts


def _bars(v):
    pts = _points(v)[:8]
    return {"title": s(v.get("title"), 70), "unit": s(v.get("unit"), 16), "points": pts} if len(pts) >= 2 else None


def _line(v):
    pts = _points(v)[:10]
    return {"title": s(v.get("title"), 70), "unit": s(v.get("unit"), 16), "points": pts} if len(pts) >= 3 else None


def _share(v):
    items = [{"label": s(i.get("label") or i.get("name"), 24), "value": s(i.get("value"), 12)} for i in v.get("items") or []
             if isinstance(i, dict) and (num(i.get("value")) or 0) > 0]
    return {"title": s(v.get("title"), 70), "items": items[:6]} if len(items) >= 2 else None


def _gauge(v):
    val = num(v.get("value"))
    if val is None:
        return None
    mx = num(v.get("max"))
    return {"title": s(v.get("title"), 60), "label": s(v.get("label"), 50), "value": s(v.get("value"), 14),
            "max": s(mx if mx else "", 10) if mx else None, "unit": s(v.get("unit"), 18)}


def _score(v):
    val = num(v.get("value"))
    if val is None:
        return None
    parts = [{"label": s(b.get("label"), 24), "value": s(b.get("value"), 8)} for b in v.get("breakdown") or []
             if isinstance(b, dict) and num(b.get("value")) is not None][:5]
    return {"title": s(v.get("title") or v.get("label"), 60), "value": s(v.get("value"), 8), "max": s(num(v.get("max")) or 10, 6), "breakdown": parts}


def _sizes(v):
    items = [{"label": s(i.get("label"), 24), "w": num(i.get("w")), "h": num(i.get("h"))} for i in v.get("items") or []
             if isinstance(i, dict) and (num(i.get("w")) or 0) > 0 and (num(i.get("h")) or 0) > 0]
    return {"title": s(v.get("title"), 70), "unit": s(v.get("unit"), 8), "items": items[:4]} if len(items) >= 2 else None


def _timeline(v):
    ev = [{"when": s(e.get("when"), 18), "what": s(e.get("what") or e.get("label"), 70)} for e in v.get("events") or []
          if isinstance(e, dict) and s(e.get("what") or e.get("label"))]
    return {"title": s(v.get("title"), 70), "events": ev[:6]} if len(ev) >= 2 else None


def _price(v):
    if num(v.get("value")) is None:
        return None
    old = s(v.get("old"), 14) if num(v.get("old")) is not None else ""
    return {"title": s(v.get("title"), 60), "label": s(v.get("label"), 50), "value": s(v.get("value"), 14), "old": old}


def _tiers(v):
    it = [{"label": s(i.get("label"), 26), "price": s(i.get("price"), 14), "note": s(i.get("note"), 40)} for i in v.get("items") or []
          if isinstance(i, dict) and num(i.get("price")) is not None and s(i.get("label"))]
    return {"title": s(v.get("title"), 70), "items": it[:4]} if len(it) >= 2 else None


def _strs(x, n, w):
    return [s(i, w) for i in x if s(i)][:n] if isinstance(x, list) else []


def _proscons(v):
    pros, cons = _strs(v.get("pros"), 5, 70), _strs(v.get("cons"), 5, 70)
    return {"title": s(v.get("title"), 70), "pros": pros, "cons": cons} if pros and cons else None


def _list(v):
    items = _strs(v.get("items"), 7, 80)
    return {"title": s(v.get("title"), 70), "items": items} if len(items) >= 2 else None


def _numbers(v):
    it = [{"value": s(i.get("value"), 14), "label": s(i.get("label"), 50)} for i in v.get("items") or []
          if isinstance(i, dict) and s(i.get("value"))]
    return {"title": s(v.get("title"), 70), "items": it[:6]} if len(it) >= 3 else None


def _specs(v):
    rows = [[s(r[0], 30), s(r[1], 40)] for r in v.get("rows") or [] if isinstance(r, list) and len(r) >= 2 and s(r[0]) and s(r[1])]
    return {"product": s(v.get("product") or v.get("title"), 60), "rows": rows[:8]} if len(rows) >= 2 else None


def _matrix(v):
    cols = [s(c, 24) for c in v.get("columns") or []][:4]
    rows = [[s(r[0], 36)] + [x if isinstance(x, bool) else s(x, 14) for x in r[1:len(cols) + 1]] for r in v.get("rows") or []
            if isinstance(r, list) and len(r) >= len(cols) + 1 and s(r[0])]
    return {"title": s(v.get("title"), 70), "columns": cols, "rows": rows[:7]} if cols and len(rows) >= 2 else None


def _before_after(v):
    b, a = v.get("before") or {}, v.get("after") or {}
    if not (isinstance(b, dict) and isinstance(a, dict) and s(b.get("value")) and s(a.get("value"))):
        return None
    return {"title": s(v.get("title"), 70), "before": {"label": s(b.get("label"), 24), "value": s(b.get("value"), 16)},
            "after": {"label": s(a.get("label"), 24), "value": s(a.get("value"), 16)}}


def _quote(v):
    t = s(v.get("text"), 200)
    return {"text": t, "source": s(v.get("source"), 50), "role": s(v.get("role"), 40)} if len(t) >= 8 else None


def _source(v):
    h = s(v.get("headline"), 140)
    return {"outlet": s(v.get("outlet") or v.get("source"), 40), "headline": h, "date": s(v.get("date"), 20)} if h else None


def _countdown(v):
    import datetime as dt
    raw = s(v.get("date"), 12)
    try:
        day = dt.date.fromisoformat(raw)
    except ValueError:
        return None
    days = (day - dt.date.today()).days
    if days < 0:
        return None
    return {"label": s(v.get("label"), 70), "date": raw, "date_text": day.strftime("%B %d, %Y").replace(" 0", " "), "days": days}


def _meter(v):
    st = str(v.get("status", "")).lower()
    c = s(v.get("claim"), 140)
    if st not in ("confirmed", "reported", "rumor") or not c:
        return None
    return {"claim": c, "status": st, "source": s(v.get("source"), 40), "confidence": num(v.get("confidence"))}


def _regions(v):
    rs = [{"name": s(r.get("name"), 28), "status": r.get("status") if r.get("status") in ("available", "soon", "no") else "available"}
          for r in v.get("regions") or [] if isinstance(r, dict) and s(r.get("name"))]
    return {"title": s(v.get("title"), 70), "regions": rs[:14]} if rs else None


def _keyword(v):
    t = s(v.get("text"), 24)
    return {"text": t, "sub": s(v.get("sub"), 80)} if t else None


def _callouts(v):
    it = [{"label": s(c.get("label"), 24), "value": s(c.get("value"), 18)} for c in v.get("callouts") or []
          if isinstance(c, dict) and (s(c.get("label")) or s(c.get("value")))]
    if not it:
        return None
    out = {"title": s(v.get("product"), 50), "callouts": it[:5]}
    a = (v.get("asset") or {}).get("path") if isinstance(v.get("asset"), dict) else None
    if a:
        out["photo"] = "file://" + str(a)
    return out


NORMALIZERS = {"timeline": _timeline, "price": _price, "tiers": _tiers, "proscons": _proscons, "list": _list,
               "numbers": _numbers, "specs": _specs, "matrix": _matrix, "before_after": _before_after, "quote": _quote,
               "source": _source, "countdown": _countdown, "meter": _meter, "regions": _regions, "keyword": _keyword,
               "callouts": _callouts, "table": _table, "stat": _stat, "title": _title, "card": _title, "versus": _versus, "ranking": _ranking,
               "bars": _bars, "line": _line, "share": _share, "gauge": _gauge, "score": _score, "sizes": _sizes}


def normalize(kind: str, v: dict):
    fn = NORMALIZERS.get(kind)
    return fn(v) if fn else None


def to_basic(kind: str, data: dict):
    """(basic_kind, spec) the old Pillow renderer understands."""
    if kind == "table":
        return "table", data
    if kind == "stat":
        return "stat", {"value": data.get("value", ""), "label": data.get("label", "")}
    return "card", {"title": data.get("title") or data.get("headline") or data.get("text") or "", "label": data.get("kicker", "")}
