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


NORMALIZERS = {"table": _table, "stat": _stat, "title": _title, "card": _title}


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
