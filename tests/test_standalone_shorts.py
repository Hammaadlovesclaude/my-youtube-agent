"""Standalone Shorts: their own stories, validated like the long-form."""
import copy
import json
import os
from datetime import datetime, timezone

import pytest

from agent import llm
from agent.longform import shorts

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "standalone_short_script.json")


@pytest.fixture
def short():
    with open(FIXTURE) as f:
        return json.load(f)


def _check(s):
    return shorts.validate(s, {x["url"] for x in s["sources"]}, s["images"])


def test_fixture_is_valid(short):
    assert _check(short) == []


def test_long_hook_is_rejected(short):
    ch = short["chapters"][0]
    ch["narration"] = ("Samsung is quietly fixing one very annoying thing about the brand new "
                       "Galaxy S27 Ultra screen that every owner keeps complaining about. ") + ch["narration"].split(". ", 1)[1]
    assert any("hook" in p for p in _check(short))


def test_greeting_opener_is_rejected(short):
    ch = short["chapters"][0]
    ch["narration"] = "Hey guys, big news. " + ch["narration"]
    assert any("greeting" in p for p in _check(short))


def test_too_long_is_rejected(short):
    short["chapters"][0]["narration"] += " More words here." * 30
    assert any("words" in p for p in _check(short))


def test_wrong_model_image_is_rejected(short):
    v = short["chapters"][0]["visuals"][1]          # S26 Ultra visual
    v["image"] = 4                                   # the charger image
    assert any("image 4" in p for p in _check(short))


def test_tables_not_allowed(short):
    short["chapters"][0]["visuals"].append(
        {"kind": "table", "columns": ["a", "b"], "rows": [["1", "2"]]})
    assert any("not allowed" in p for p in _check(short))


def test_needs_exactly_one_chapter(short):
    short["chapters"].append(copy.deepcopy(short["chapters"][0]))
    assert any("one chapter" in p for p in _check(short))


def test_pick_skips_covered_and_duplicate_products(monkeypatch):
    heads = [{"title": t, "summary": "", "source": "x", "url": f"https://x/{n}",
              "published": datetime.now(timezone.utc)}
             for n, t in enumerate(["iPhone 18 Pro leak", "Pixel 11 price", "Switch 2 Lite"])]
    monkeypatch.setattr(llm, "generate", lambda *a, **k: {"stories": [
        {"product": "iPhone 18 Pro", "article_indices": [0]},
        {"product": "Google Pixel 11", "article_indices": [1]},
        {"product": "Pixel 11", "article_indices": [1]},
        {"product": "Nintendo Switch 2 Lite", "article_indices": [2]}]})
    got = [s["product"] for s in shorts.pick_stories(heads, ["Apple iPhone 18 Pro"], 2)]
    assert got == ["Google Pixel 11", "Nintendo Switch 2 Lite"]


def test_recent_products_reads_both_histories(monkeypatch):
    today = datetime.now(timezone.utc).date().isoformat()
    monkeypatch.setattr(shorts, "load_history", lambda: [{"product": "Galaxy S27 Ultra", "date": today}])
    monkeypatch.setattr(shorts, "load_shorts_history",
                        lambda: [{"product": "Pixel 11", "date": today},
                                 {"product": "Old Thing 1", "date": "2020-01-01"}])
    assert shorts.recent_products() == ["Galaxy S27 Ultra", "Pixel 11"]


def test_music_credit_names_tracks():
    from agent.longform import render
    assert render.music_credit([]) is None
    c = render.music_credit(["Pamgaea", "Pamgaea", "Blip Stream"])
    assert '"Blip Stream", "Pamgaea"' in c and "Kevin MacLeod" in c and "4.0" in c


def test_short_description_has_sources_and_credit(short):
    d = shorts.short_description(short, [], ["Ouroboros"])
    assert short["sources"][0]["url"] in d and '"Ouroboros"' in d and "#shorts" in d
