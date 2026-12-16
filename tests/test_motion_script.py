"""Script side of the motion graphics: prompt docs, repair and validation of what Gemini sends back."""
import copy
import datetime as dt
import json
import os

import pytest

from agent import llm
from agent.longform import research, shorts
from agent.longform import script_graphics as sg
from agent.longform.motion import catalog

HERE = os.path.dirname(__file__)
LONG = os.path.join(HERE, "fixtures", "longform_sample_script.json")
SHORT = os.path.join(HERE, "fixtures", "standalone_short_script.json")

SOON = dt.date.today() + dt.timedelta(days=45)
NEXT_YEAR = dt.date.today() + dt.timedelta(days=400)


def _load(path):
    with open(path) as f:
        return json.load(f)


def _urls(s):
    return {x["url"] for x in s["sources"]}


# ------------------------------------------------------- docs per kind ---

def test_every_kind_has_an_example_and_a_requirement():
    for kind in catalog.KINDS:
        assert kind in sg.EXAMPLES, f"add an example for kind {kind!r} to script_graphics.EXAMPLES"
        assert kind in sg.NEEDS, f"add a requirement line for kind {kind!r} to script_graphics.NEEDS"
        assert sg.example(kind)["kind"] == kind
        assert sg.norm(kind, sg.example(kind)) is not None, kind


def test_prompts_document_every_askable_kind():
    long_prompt = research.WRITE_PROMPT.format(product="p", brand="b", angle="a", words=1, minutes=3, chapters_min=5,
                                               chapters_max=7, articles="x", images="y", graphics=sg.graphics_doc())
    short_prompt = shorts.WRITE_PROMPT.format(product="p", brand="b", angle="a", low=1, high=2, articles="x", images="y",
                                              short_note=sg.SHORT_NOTE, graphics=sg.graphics_doc())
    for kind in catalog.KINDS:
        if kind in sg.INTERNAL_KINDS + sg.SHAPE_KINDS:
            continue
        assert f'"kind": "{kind}"' in long_prompt, kind
        assert f'"kind": "{kind}"' in short_prompt, kind
    for kind in sg.SHAPE_KINDS:
        assert f'"kind": "{kind}"' in long_prompt


def test_script_kinds_follow_the_catalog():
    assert set(research.DATA_KINDS) == set(catalog.KINDS) - {"title", "table", "stat", "callouts"}
    assert set(shorts.SHORT_GRAPHICS) == set(research.DATA_KINDS)


def test_doc_countdown_example_is_in_the_future():
    day = dt.date.fromisoformat(sg.example("countdown")["date"])
    assert day > dt.date.today()


# --------------------------------------------------- messy graphics ---

def _fmt(day, fmt):
    return day.strftime(fmt).replace(" 0", " ")


MESSY = {
    "versus": [
        {"kind": "comparison", "title": "A20 Pro vs Snapdragon 9 Gen 6", "data": {"items": [
            {"metric": "Single-core", "A20 Pro": "3,920 pts", "Snapdragon 9 Gen 6": "3,410 pts"}]}},
        {"kind": "versus", "names": "A20 Pro vs M5", "items": [{"name": "GPU", "value_a": 62, "value_b": 59}]},
        {"kind": "vs", "products": ["A20", "M5"], "comparisons": [["Battery", "36 h", "31 h"]]},
        {"kind": "versus", "names": ["A20", "M5"], "items": [{"label": "GPU", "a": "62 fps", "b": "59 fps", "better": "More"}]},
    ],
    "ranking": [
        {"kind": "rank", "title": "Charging", "items": [{"model": "OnePlus 15", "amount": "120 W"}, {"model": "Pixel", "amount": 45}]},
        {"kind": "ranking", "data": ["OnePlus 15: 120 W", "Pixel 11 Pro: 45 W", "iPhone 18 - 35 W"]},
        {"kind": "leaderboard", "items": {"OnePlus 15": 120, "Pixel": 45}},
        {"kind": "ranking", "items": [{"name": "A", "value": {"amount": 5}}, {"name": "B", "value": ["7 W"]}]},
    ],
    "bars": [
        {"kind": "chart", "title": "Battery", "data": {"points": [{"name": "S26", "val": "31 h"}, {"name": "S27", "val": 36}]}},
        {"kind": "bar_chart", "values": {"S26": 31, "S27": 36}},
        {"kind": "bars", "points": "S26: 31\nS27: 36"},
    ],
    "line": [
        {"kind": "trend", "series": [{"x": "Q1", "y": 6.2}, {"x": "Q2", "y": 7.1}, {"x": "Q3", "y": "6.8m"}]},
        {"kind": "line", "points": ["Q1: 6.2", "Q2: 7.1", "Q3: 6.8"]},
    ],
    "share": [
        {"kind": "pie", "items": [{"name": "Apple", "percent": "19%"}, {"name": "Samsung", "share": 22}]},
        {"kind": "share", "items": {"Apple": 19, "Samsung": 22, "Others": "59 %"}},
    ],
    "gauge": [
        {"kind": "gauge", "name": "Peak brightness", "val": 2600, "maximum": "3,000 nits", "units": "nits"},
        {"kind": "dial", "data": {"value": "2,600 nits", "limit": 3000}},
    ],
    "score": [
        {"kind": "rating", "rating": "8.6/10", "categories": {"Camera": 9.2, "Battery": "8.8"}},
        {"kind": "score", "score": 8.6, "breakdown": "Camera: 9.2\nBattery: 8.8"},
    ],
    "sizes": [
        {"kind": "size", "devices": [{"name": "S27", "width": "78.1 mm", "height": 163.4}, {"name": "P11", "width": 72, "height": 152}]},
        {"kind": "sizes", "items": [["S27", 78.1, 163.4], ["P11", 72, 152]]},
    ],
    "timeline": [
        {"kind": "events", "events": ["Aug 12: Invites go out", "Sep 11 - In stores"]},
        {"kind": "timeline", "items": [{"date": "Aug 12", "event": "Invites"}, {"date": "Sep 11", "description": "Stores"}]},
        {"kind": "timeline", "events": {"Aug 12": "Invites", "Sep 11": "Stores"}},
    ],
    "price": [
        {"kind": "pricing", "price": 999, "was": "$1,099", "name": "Pixel 11 Pro"},
        {"kind": "price", "data": {"amount": "$999 USD"}},
    ],
    "tiers": [
        {"kind": "tier", "tiers": {"128 GB": "$799", "256 GB": "$899"}},
        {"kind": "tiers", "options": [{"storage": "128 GB", "cost": 799}, {"storage": "256 GB", "cost": 899}]},
    ],
    "proscons": [
        {"kind": "pros_cons", "positives": "Brighter screen; Longer battery", "negatives": "Still $1,199, Heavy"},
        {"kind": "proscons", "pros": [{"text": "Bright"}, "Fast"], "cons": {"Pricey": "$1,199"}},
        {"kind": "proscons", "data": {"pros": ["a"], "cons": ["b"]}},
    ],
    "list": [
        {"kind": "bullets", "points": "- Titanium frame\n- 120 Hz display"},
        {"kind": "list", "items": [{"text": "Titanium"}, {"label": "120 Hz"}]},
        {"kind": "list", "items": "Titanium frame, 120 Hz display, Qi2 magnets"},
    ],
    "numbers": [
        {"kind": "stats", "items": [{"number": "200 MP", "caption": "camera"}, {"number": "5,000 mAh", "caption": "battery"},
                                    {"number": 1199, "caption": "price"}]},
        {"kind": "numbers", "data": {"200 MP": "camera", "5,000 mAh": "battery", "$1,199": "price"}},
    ],
    "specs": [
        {"kind": "spec_sheet", "model": "Galaxy S27 Ultra", "specs": {"Display": "6.9 in", "Chip": "Snapdragon"}},
        {"kind": "specs", "title": "S27", "rows": [{"spec": "Display", "value": "6.9 in"}, {"name": "RAM", "val": 16}]},
        {"kind": "specs", "product": "S27", "rows": ["Display: 6.9 in", "Chip - Snapdragon"]},
    ],
    "matrix": [
        {"kind": "feature_matrix", "products": ["Pixel 11", "S27"], "features": [
            {"feature": "Satellite SOS", "values": ["yes", "no"]}, {"name": "Face unlock", "Pixel 11": "3D", "S27": "2D"}]},
        {"kind": "matrix", "columns": ["A", "B"], "rows": [["Stylus", True], ["Face", "3D", "2D"]]},
    ],
    "before_after": [
        {"kind": "beforeafter", "old": "24 h", "new": "36 h"},
        {"kind": "change", "before_label": "Last year", "before_value": 24, "after_label": "This year", "after_value": 36},
        {"kind": "before_after", "before": {"val": "24 h"}, "after": "36 h"},
    ],
    "quote": [
        {"kind": "pullquote", "quote": "\"It is the biggest camera change in five years.\"", "author": "Mark Gurman", "outlet": "Bloomberg"},
        {"kind": "quote", "data": {"text": "It is the biggest camera change in five years."}},
    ],
    "source": [
        {"kind": "headline", "title": "Apple plans a thinner iPhone", "publication": "Bloomberg", "published": "Dec 14"},
        {"kind": "source", "outlet": "Bloomberg", "headline": "Apple plans a thinner iPhone"},
    ],
    "countdown": [
        {"kind": "release_date", "title": "Pixel 11 on sale", "when": _fmt(SOON, "%B %d, %Y")},
        {"kind": "countdown", "label": "Pixel 11", "date": _fmt(NEXT_YEAR, "%d %b %Y")},
        {"kind": "countdown", "label": "Pixel 11", "date": _fmt(SOON, "%b %d")},
        {"kind": "countdown", "label": "Pixel 11", "date": SOON.isoformat() + "T09:00:00Z"},
    ],
    "meter": [
        {"kind": "rumor_meter", "text": "Samsung drops the S Pen slot", "rating": "Unconfirmed leak", "outlet": "Ice Universe"},
        {"kind": "meter", "claim": "Apple makes the M5 Mac mini", "status": "Confirmed"},
        {"kind": "meter", "claim": "Pixel 11 has a bigger battery", "status": "Reportedly"},
    ],
    "regions": [
        {"kind": "map", "countries": ["United States", "India"]},
        {"kind": "availability", "regions": {"United States": "Available now", "India": "coming soon", "China": "not available"}},
        {"kind": "regions", "regions": [{"country": "Japan", "availability": "later"}, "Brazil: soon"]},
    ],
    "keyword": [
        {"kind": "word", "word": "Thinner", "subtitle": "7.9 mm"},
        {"kind": "keyword", "text": "The slimmest iPhone ever made by Apple", "sub": ""},
    ],
    "callouts": [
        {"kind": "annotations", "product": "Galaxy S27 Ultra", "specs": {"Main camera": "200 MP", "Battery": "5,000 mAh"}},
        {"kind": "callouts", "title": "Galaxy S27 Ultra", "items": [{"name": "Main camera", "spec": "200 MP"}, ["Battery", "5,000 mAh"]]},
    ],
    "table": [
        {"kind": "comparison_table", "headers": ["Spec", "A", "B"], "data": [{"Spec": "Chip", "A": "M4", "B": "M5"}]},
        {"kind": "table", "columns": ["Spec", "A"], "rows": [["Chip"], ["RAM", "16", "extra"], "Price | $9"]},
    ],
    "stat": [
        {"kind": "big_number", "number": 399, "title": "starting price"},
        {"kind": "stat", "data": {"value": "36 h", "label": "battery"}},
    ],
}


def test_messy_variants_cover_every_kind():
    assert set(MESSY) >= (set(catalog.KINDS) - {"title"})


CASES = [(kind, n) for kind, vs in MESSY.items() for n in range(len(vs))]


def _chapter_script(visuals, narration=None):
    s = _load(LONG)
    ch = s["chapters"][1]
    if narration:
        ch["narration"] = narration
    ch["visuals"] = copy.deepcopy(visuals)
    return s


@pytest.mark.parametrize("kind,n", CASES)
def test_messy_graphic_is_repaired_into_something_drawable(kind, n):
    v = copy.deepcopy(MESSY[kind][n])
    assert sg.canonical_kind(v) == kind
    s = _chapter_script([v, {"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}])
    out = research.repair(s, [])["chapters"][1]["visuals"]
    assert out[0]["kind"] == kind, (v, out[0])
    assert sg.norm(kind, out[0]) is not None
    # drawable means data.normalize keeps real content: no empty strings where text belongs
    clean = sg.norm(kind, out[0])
    assert any(x not in ("", [], None) for x in clean.values())


def test_repaired_values_keep_what_gemini_meant():
    r = lambda v: research.repair(_chapter_script([v, {"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}]), [])["chapters"][1]["visuals"][0]
    ver = sg.norm("versus", r(MESSY["versus"][0]))
    assert ver["names"] == ["A20 Pro", "Snapdragon 9 Gen 6"]
    assert (ver["items"][0]["label"], ver["items"][0]["a"], ver["items"][0]["b"]) == ("Single-core", "3,920 pts", "3,410 pts")
    assert [i["value"] for i in sg.norm("ranking", r(MESSY["ranking"][1]))["items"]] == ["120 W", "45 W", "35 W"]
    assert [i["value"] for i in sg.norm("ranking", r(MESSY["ranking"][3]))["items"]] == ["5", "7 W"]
    assert [(p["label"], p["value"]) for p in sg.norm("bars", r(MESSY["bars"][1]))["points"]] == [("S26", "31"), ("S27", "36")]
    pc = sg.norm("proscons", r(MESSY["proscons"][0]))
    assert pc["pros"] == ["Brighter screen", "Longer battery"] and pc["cons"] == ["Still $1,199", "Heavy"]
    assert sg.norm("list", r(MESSY["list"][2]))["items"] == ["Titanium frame", "120 Hz display", "Qi2 magnets"]
    q = sg.norm("quote", r(MESSY["quote"][0]))
    assert q["text"].startswith("It is the biggest") and q["source"] == "Mark Gurman" and q["role"] == "Bloomberg"
    assert sg.norm("meter", r(MESSY["meter"][0]))["status"] == "rumor"
    assert sg.norm("meter", r(MESSY["meter"][1]))["status"] == "confirmed"
    assert sg.norm("meter", r(MESSY["meter"][2]))["status"] == "reported"
    regs = {x["name"]: x["status"] for x in sg.norm("regions", r(MESSY["regions"][1]))["regions"]}
    assert regs == {"United States": "available", "India": "soon", "China": "no"}
    assert sg.norm("countdown", r(MESSY["countdown"][0]))["date"] == SOON.isoformat()
    assert sg.norm("countdown", r(MESSY["countdown"][2]))["date"] == SOON.isoformat()
    kw = sg.norm("keyword", r(MESSY["keyword"][1]))
    assert len(kw["text"]) <= 24 and kw["sub"]
    m = sg.norm("matrix", r(MESSY["matrix"][0]))
    assert m["columns"] == ["Pixel 11", "S27"] and m["rows"][0][1:] == [True, False] and m["rows"][1][1:] == ["3D", "2D"]
    ba = sg.norm("before_after", r(MESSY["before_after"][1]))
    assert ba["before"] == {"label": "Last year", "value": "24"} and ba["after"]["value"] == "36"


def test_number_values_become_shown_text():
    v = research.repair(_chapter_script([{"kind": "gauge", "label": "x", "value": 2600, "max": 3000.0},
                                         {"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}]), [])["chapters"][1]["visuals"][0]
    assert v["value"] == "2,600" and float(v["max"].replace(",", "")) == 3000


def test_kind_synonyms_and_case():
    for raw, want in (("Comparison", "versus"), ("pie chart", "share"), ("PROS-CONS", "proscons"), ("bar_chart", "bars"),
                      ("Line Chart", "line"), ("count down", "countdown"), ("stock", "stock"), ("b-roll", "stock")):
        assert sg.canonical_kind({"kind": raw}) == want, raw
    assert sg.canonical_kind({"kind": "zzz"}) is None
    assert sg.canonical_kind({"kind": "", "pros": ["a"], "cons": ["b"]}) == "proscons"
    assert sg.canonical_kind({"points": [1]}) == "bars"
    assert sg.canonical_kind({}) is None


# ------------------------------------------------- drop, stand-in, notes ---

def test_unfixable_graphic_is_replaced_not_left_empty(monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    s = _chapter_script([{"kind": "versus", "names": ["A"], "items": []}])
    notes = []
    research.repair(s, [], notes, product="Samsung Galaxy S27 Ultra")
    vis = s["chapters"][1]["visuals"]
    assert len(vis) == 1 and vis[0]["kind"] in ("product", "concept", "stock")
    assert research.match.phrase_index(vis[0]["say"], s["chapters"][1]["narration"]) >= 0
    assert notes and "versus" in notes[0] and "chapter 1 visual 0" in notes[0] and "2-5 entries" in notes[0]
    assert research.validate(s, _urls(s)) == [] or all("graphic" not in p for p in research.validate(s, _urls(s)))


def test_unfixable_graphic_is_just_dropped_when_the_chapter_has_plenty():
    s = _chapter_script([{"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}, {"kind": "stat", "value": "3"},
                         {"kind": "gauge", "label": "no value"}])
    research.repair(s, [])
    assert [v["kind"] for v in s["chapters"][1]["visuals"]] == ["stat", "stat", "stat"]


def test_unknown_kind_and_non_object_visuals_are_dropped_with_notes():
    s = _chapter_script([{"kind": "hologram", "x": 1}, 7, None, "not json", {"kind": "stat", "value": "1"},
                         {"kind": "stat", "value": "2"}])
    notes = []
    research.repair(s, [], notes)
    assert [v["kind"] for v in s["chapters"][1]["visuals"]] == ["stat", "stat"]
    assert len(notes) == 4 and "hologram" in notes[0]


def test_json_string_visual_is_parsed():
    s = _chapter_script([json.dumps({"kind": "price", "value": "$399"}), {"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}])
    assert research.repair(s, [])["chapters"][1]["visuals"][0]["kind"] == "price"


def test_graphic_say_that_is_not_in_the_narration_is_removed():
    s = _chapter_script([{"kind": "price", "value": "$399", "say": "words nobody said"}, {"kind": "stat", "value": "1"}, {"kind": "stat", "value": "2"}])
    assert "say" not in research.repair(s, [])["chapters"][1]["visuals"][0]


def test_validate_names_the_visual_and_what_it_needs(monkeypatch):
    s = _chapter_script([{"kind": "versus", "names": ["A"], "items": []}, {"kind": "countdown", "label": "x", "date": "2001-01-01"}])
    problems = research.validate(s, _urls(s))
    assert any("chapter 1" in p and "visual 0 versus graphic is missing" in p and "items: 2-5 entries with label/a/b" in p
               for p in problems)
    assert any("visual 1 countdown graphic is missing" in p and "ISO date" in p for p in problems)


def test_every_kind_reports_a_specific_problem_when_empty():
    for kind in research.DATA_KINDS + research.PHOTO_GRAPHICS:
        s = _chapter_script([{"kind": kind}])
        assert any(f"visual 0 {kind} graphic is missing required fields: {sg.NEEDS[kind]}" in p
                   for p in research.validate(s, _urls(s))), kind


def test_table_stays_for_validate_to_flag():
    s = _chapter_script([{"kind": "table", "columns": ["a"], "rows": []}])
    research.repair(s, [])
    assert s["chapters"][1]["visuals"][0]["kind"] == "table"
    assert any("table needs" in p for p in research.validate(s, _urls(s)))


def test_repair_unwraps_a_script_inside_a_list_or_string():
    s = _load(LONG)
    for wrapped in ([s], json.dumps(s), {"script": s}):
        out = research.repair(copy.deepcopy(wrapped), [])
        assert isinstance(out, dict) and len(out["chapters"]) == len(s["chapters"])


def test_claim_status_words_are_mapped():
    s = _load(LONG)
    s["chapters"][0]["claims"][0]["status"] = "Rumour (unconfirmed)"
    s["chapters"][0]["claims"][1 if len(s["chapters"][0]["claims"]) > 1 else 0]["status"] = "Confirmed"
    research.repair(s, [])
    assert s["chapters"][0]["claims"][0]["status"] in ("rumor", "confirmed")
    s["chapters"][0]["claims"][0]["status"] = "probably"
    research.repair(s, [])
    assert s["chapters"][0]["claims"][0]["status"] == "probably"


# --------------------------------------------------------------- crashes ---

JUNK = [None, 0, 5, "x", "", [], {}, [None], [[]], {"chapters": None}, {"chapters": {}}, {"chapters": "no"},
        {"chapters": [None, 3, "x", [], {}]}, {"chapters": [{"visuals": "abc", "narration": 5, "claims": 7}]},
        {"chapters": [{"visuals": {"kind": "stat"}, "narration": ["a", "b"], "claims": {"status": 1}}] * 5},
        {"chapters": [{"title": ["x"], "narration": None, "claims": [None, 3, {"status": []}], "visuals": [
            {"kind": "versus", "names": 5, "items": 9}, {"kind": ["x"]}, {"kind": "gauge", "value": [[]]},
            {"kind": "bars", "points": {"a": {"b": {"c": 1}}}}, {"kind": "table", "columns": 4, "rows": "r"},
            {"kind": "matrix", "columns": [None], "rows": [None, 5, [None]]}, {"kind": "regions", "regions": [None, [], 5]},
            {"kind": "countdown", "date": [1], "label": {}}, {"kind": "list", "items": [[1], {}, None]},
            {"kind": "specs", "rows": [[1], {"a": 1}, "x"]}, {"kind": "callouts", "callouts": 7, "product": 3}]}] * 5}]


@pytest.mark.parametrize("junk", JUNK)
def test_junk_never_crashes_repair_or_validate(junk):
    out = research.repair(copy.deepcopy(junk), [])
    research.validate(out, set())
    research.validate(copy.deepcopy(junk), set())
    out = research.repair(copy.deepcopy(junk), [], tables=False, always=True)
    shorts.validate(out, set(), [])
    shorts.validate(shorts._one_chapter(shorts.research.unwrap_script(copy.deepcopy(junk))), set(), [])


@pytest.mark.parametrize("kind", sorted(set(catalog.KINDS) | {"product", "concept", "stock"}))
@pytest.mark.parametrize("junk", [None, 5, "x", [], {}, [None], {"a": 1}, [[1, 2]], {"x": {"y": [1]}}, float("inf")])
def test_junk_fields_never_crash_a_graphic(kind, junk):
    v = {"kind": kind}
    for key in ("title", "label", "value", "items", "points", "names", "columns", "rows", "before", "after", "pros", "cons",
                "text", "date", "status", "regions", "callouts", "events", "breakdown", "data", "say", "image", "product"):
        v[key] = junk
    s = _chapter_script([v])
    research.validate(research.repair(s, [], tables=False, always=True), set())
    sg.coerce(kind, v)


# ----------------------------------------------------------------- Shorts ---

def _short_articles(s):
    return [{"url": x["url"], "source": x["name"], "title": x["title"], "text": "text", "images": []} for x in s["sources"]]


def _run_short(monkeypatch, replies):
    s = _load(SHORT)
    queue = list(replies(s))
    seen = []

    def fake(prompt, **k):
        seen.append(prompt)
        return queue.pop(0)

    monkeypatch.setattr(llm, "generate", fake)
    monkeypatch.setattr(shorts.research, "vet_images", lambda im: im)
    monkeypatch.setattr(shorts.research, "collect_images", lambda a, limit=0: s["images"])
    story = {"product": s["product"], "brand": s["brand"], "angle": "a"}
    return shorts.write_script(story, _short_articles(s)), seen, s


def test_short_prompt_documents_every_graphic(monkeypatch):
    out, seen, _ = _run_short(monkeypatch, lambda s: [s])
    for kind in research.DATA_KINDS + research.PHOTO_GRAPHICS:
        assert f'"kind": "{kind}"' in seen[0], kind


def test_short_survives_every_kind_of_bad_graphic(monkeypatch):
    def replies(s):
        bad = copy.deepcopy(s)
        bad["chapters"][0]["visuals"] += [
            {"kind": "versus", "names": ["A"]}, {"kind": "table", "columns": ["a", "b"], "rows": [["1", "2"]]},
            {"kind": "price", "value": "$399", "say": "never said"}, {"kind": "pie", "items": {"Apple": 19, "Samsung": 22}}]
        return [bad]
    out, seen, s = _run_short(monkeypatch, replies)
    assert len(seen) == 1                       # no second attempt for graphics
    kinds = [v["kind"] for v in out["chapters"][0]["visuals"]]
    assert "table" not in kinds and "versus" not in kinds
    assert "share" in kinds and "price" in kinds and len(kinds) == 10
    assert shorts.validate(out, _urls(s), s["images"]) == []


def test_short_survives_unknown_kinds_and_junk(monkeypatch):
    def replies(s):
        bad = copy.deepcopy(s)
        bad["chapters"][0]["visuals"] += [{"kind": "hologram"}, "junk", None, {"kind": "gauge"},
                                          {"kind": "countdown", "label": "x", "date": "2001-01-01"}]
        return [bad]
    out, seen, s = _run_short(monkeypatch, replies)
    assert len(seen) == 1 and len(out["chapters"][0]["visuals"]) <= 10
    assert shorts.validate(out, _urls(s), s["images"]) == []


def test_short_with_too_many_visuals_loses_graphics_first(monkeypatch):
    def replies(s):
        bad = copy.deepcopy(s)
        bad["chapters"][0]["visuals"] += [{"kind": "price", "value": f"${n}99"} for n in range(1, 9)]
        return [bad]
    out, seen, s = _run_short(monkeypatch, replies)
    kinds = [v["kind"] for v in out["chapters"][0]["visuals"]]
    assert len(kinds) == 10 and kinds.count("concept") + kinds.count("product") == 5 and len(seen) == 1


def test_short_accepts_graphic_in_a_list_or_two_chapters(monkeypatch):
    def replies(s):
        two = copy.deepcopy(s)
        two["chapters"].append(copy.deepcopy(s["chapters"][0]))
        two["chapters"][0]["narration"] = s["chapters"][0]["narration"]
        two["chapters"][1]["narration"] = "Short extra words."
        two["chapters"][1]["visuals"] = []
        return [[two]]
    out, _, s = _run_short(monkeypatch, replies)
    assert len(out["chapters"]) == 1


def test_short_feeds_removed_graphics_back_when_it_must_retry(monkeypatch):
    def replies(s):
        bad = copy.deepcopy(s)
        bad["chapters"][0]["visuals"].append({"kind": "versus", "names": ["A"]})
        bad["chapters"][0]["narration"] = "Hey guys, " + bad["chapters"][0]["narration"]
        return [bad, s]
    out, seen, _ = _run_short(monkeypatch, replies)
    assert len(seen) == 2 and "visual" in seen[1] and "items: 2-5 entries with label/a/b" in seen[1]


def test_short_allows_callouts_with_a_real_photo():
    s = _load(SHORT)
    allowed = _urls(s)
    ch = s["chapters"][0]
    name = next(v["product"] for v in ch["visuals"] if v["kind"] == "product")
    say = next(v["say"] for v in ch["visuals"] if v["kind"] == "product")
    ch["visuals"].append({"kind": "callouts", "product": name, "say": say, "callouts": [
        {"label": "Display", "value": "6.9 in"}, {"label": "Battery", "value": "5,000 mAh"}]})
    assert shorts.validate(s, allowed, s["images"]) == []
    ch["visuals"][-1]["callouts"] = []
    assert any("callouts graphic is missing" in p for p in shorts.validate(s, allowed, s["images"]))


# -------------------------------------------------------- long-form loop ---

@pytest.fixture(autouse=True)
def _hooks_off(monkeypatch):
    # These tests pin the validate/lengthen loop; the hook retry has its own tests in test_hooks.py.
    monkeypatch.setattr(research.hooks, "chapter_problems", lambda script: [])


def test_long_form_write_script_drops_a_bad_graphic_without_retrying(monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    s = _load(LONG)
    s["chapters"][1]["visuals"] += [{"kind": "versus", "names": ["A"]}, {"kind": "pie", "items": {"Apple": 19, "Samsung": 22}}]
    calls = []
    monkeypatch.setattr(llm, "generate", lambda *a, **k: calls.append(1) or copy.deepcopy(s))
    monkeypatch.setattr(research, "vet_images", lambda im: im)
    monkeypatch.setattr(research, "collect_images", lambda a, limit=30: s["images"])
    arts = [{"url": x["url"], "source": x["name"], "title": x["title"], "text": "t", "images": []} for x in s["sources"]]
    out = research.write_script({"product": s["product"], "brand": s["brand"]}, arts)
    assert len(calls) == 1
    kinds = [v["kind"] for v in out["chapters"][1]["visuals"]]
    assert "share" in kinds and "versus" not in kinds


# ------------------------------------------------ thin sources (CI run) ---

def _cut(text, n):
    return " ".join(text.split()[:n]).rstrip(",;") + "."


def _short_long_script(minutes_words=(18, 40, 40, 40)):
    s = _load(LONG)
    full = [c["narration"] for c in s["chapters"]]
    for c, n in zip(s["chapters"], minutes_words):
        c["narration"] = _cut(c["narration"], n)
    return s, full


def _long_run(monkeypatch, replies, minutes="3"):
    monkeypatch.setenv("LONGFORM_MINUTES", minutes)
    s = _load(LONG)
    seen = []
    queue = list(replies(s))

    def fake(prompt, **k):
        seen.append(prompt)
        return queue.pop(0)

    monkeypatch.setattr(llm, "generate", fake)
    monkeypatch.setattr(research, "vet_images", lambda im: im)
    monkeypatch.setattr(research, "collect_images", lambda a, limit=30: s["images"])
    arts = [{"url": x["url"], "source": x["name"], "title": x["title"], "text": "t", "images": []} for x in s["sources"]]
    story = {"product": s["product"], "brand": s["brand"]}
    return story, arts, seen, s


def test_length_problems_are_recognised():
    assert research.is_length_problem("narration totals 274 words; needs 620-1007")
    assert research.is_length_problem("chapter 0 ('x') narration is under 25 words")
    assert research.is_length_problem("narration is 48 words; needs 90-150")
    assert not research.is_length_problem("narration totals 1200 words; needs 620-1007")
    assert not research.is_length_problem("narration is 200 words; needs 90-150")
    assert not research.is_length_problem("chapter 0 narration contains markup or stage directions")


def test_short_script_is_lengthened_by_a_targeted_follow_up(monkeypatch):
    def replies(s):
        short, full = _short_long_script()
        short["chapters"][1]["visuals"].append({"kind": "stock", "query": "person typing", "say": "words nobody said anywhere"})
        grown = {"narration": {str(n): t for n, t in enumerate(full)}}
        return [short, grown]
    story, arts, seen, s = _long_run(monkeypatch, replies)
    out = research.write_script(story, arts)
    assert len(seen) == 2 and "too short" in seen[1] and "Keep every existing sentence" in seen[1]
    assert research.validate(out, _urls(s), 3, out["images"]) == []
    stock = next(v for v in out["chapters"][1]["visuals"] if v["kind"] == "stock")
    assert research.match.phrase_index(stock["say"], out["chapters"][1]["narration"]) >= 0
    assert [c["title"] for c in out["chapters"]] == [c["title"] for c in s["chapters"]]       # nothing else rewritten


def test_thin_sources_get_a_shorter_script_rather_than_a_failure(monkeypatch):
    def replies(s):
        s["chapters"][3]["narration"] += " " + s["chapters"][1]["narration"]       # ~490 words, a 5-minute video wants 620
        return [s, {}]
    story, arts, seen, s = _long_run(monkeypatch, replies, minutes="5")
    out = research.write_script(story, arts)
    assert 450 <= research.narration_words(out) < 620 and len(seen) == 2
    assert any("totals" in p for p in research.validate(out, _urls(s), 5, out["images"]))      # strict check still says short
    assert research.validate(out, _urls(s), 5, out["images"], min_words=research.word_floor(5)) == []


def test_script_below_the_floor_still_fails_after_every_try(monkeypatch):
    def replies(s):
        short, _ = _short_long_script()
        return [short, {}, short, {}, short, {}]
    story, arts, seen, s = _long_run(monkeypatch, replies, minutes="5")
    with pytest.raises(RuntimeError, match="after 3 attempts"):
        research.write_script(story, arts)
    assert len(seen) == 6


def test_best_attempt_is_what_gets_fixed_next(monkeypatch):
    def replies(s):
        worse, _ = _short_long_script((5, 10, 10, 10))
        better, _ = _short_long_script((18, 60, 60, 60))
        return [worse, {}, better, {}, s]
    story, arts, seen, s = _long_run(monkeypatch, replies, minutes="3")
    out = research.write_script(story, arts)
    assert len(seen) == 5 and research.narration_words(out) == research.narration_words(s)
    assert research.narration_words(_load(LONG)) > 0 and _cut(s["chapters"][1]["narration"], 60) in seen[4]


def test_say_that_is_a_near_miss_snaps_to_the_narration():
    narration = "The Galaxy S27 Ultra gets a brighter privacy screen this year, according to Ice Universe on Weibo."
    for said, expect_in in (("brighter privacy display this year", "brighter privacy"), ("Galaxy S27 Ultra gets a brighter screen", "Galaxy S27 Ultra")):
        v = {"kind": "stock", "query": "x", "say": said}
        research._fix_say(v, narration, 0, 1, set())
        assert research.match.phrase_index(v["say"], narration) >= 0 and expect_in in v["say"]
    v = {"kind": "stock", "query": "x", "say": "nothing alike zebra quartz"}
    research._fix_say(v, narration, 0, 1, set())
    assert research.match.phrase_index(v["say"], narration) >= 0
    g = {"kind": "price", "value": "$1", "say": "nothing alike"}
    research._fix_say(g, narration, 0, 1, set())
    assert "say" not in g


def _short_with(s, words, visuals):
    ch = s["chapters"][0]
    ch["narration"] = _cut(ch["narration"], words)
    ch["visuals"] = visuals
    return s


def test_short_ci_failure_shapes_are_fixed_not_rejected(monkeypatch):
    """48 words and 2 visuals; 66 words and no pictures; 84 words and 1 visual: all rebuilt from the narration."""
    for words, visuals in ((48, [{"kind": "stat", "value": "$399"}]), (66, []),
                           (84, [{"kind": "product", "product": "Samsung Galaxy S27 Ultra", "say": "bogus words here"}])):
        def replies(s, words=words, visuals=visuals):
            full = s["chapters"][0]["narration"]
            return [_short_with(copy.deepcopy(s), words, copy.deepcopy(visuals)), {"narration": {"0": full}}]
        out, seen, s = _run_short(monkeypatch, replies)
        assert len(seen) == 2 and shorts.validate(out, _urls(s), s["images"]) == []
        assert 4 <= len(out["chapters"][0]["visuals"]) <= 10


def test_short_of_84_words_is_accepted_when_it_cannot_grow(monkeypatch):
    def replies(s):
        return [_short_with(copy.deepcopy(s), 84, copy.deepcopy(s["chapters"][0]["visuals"])), {}]
    out, seen, s = _run_short(monkeypatch, replies)
    assert 70 <= research.narration_words(out) < 90 and len(seen) == 2


def test_short_below_70_words_fails_after_every_try(monkeypatch):
    def replies(s):
        bad = _short_with(copy.deepcopy(s), 48, copy.deepcopy(s["chapters"][0]["visuals"]))
        return [bad, {}] * 3
    with pytest.raises(RuntimeError, match="Short failed validation"):
        _run_short(monkeypatch, replies)


def test_llm_retries_whole_chain_when_models_are_busy(monkeypatch):
    from agent import llm
    calls, slept = [], []
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODELS", "m1")
    monkeypatch.setattr(llm.usage, "take", lambda *_: None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: slept.append(s))

    def fake(model, *a, **k):
        calls.append(model)
        if len(calls) < 4:
            raise llm._HTTPFailure(503, "busy")
        return "ok"
    monkeypatch.setattr(llm, "_gemini", fake)
    assert llm.generate("hi") == "ok"
    assert 45 in slept


def test_llm_gives_up_at_once_on_daily_caps(monkeypatch):
    from agent import llm
    slept = []
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODELS", "m1")
    monkeypatch.setattr(llm.usage, "take", lambda *_: None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: slept.append(s))

    def fake(model, *a, **k):
        raise llm._HTTPFailure(429, "cap")
    monkeypatch.setattr(llm, "_gemini", fake)
    import pytest
    with pytest.raises(llm.LLMError):
        llm.generate("hi")
    assert not slept
