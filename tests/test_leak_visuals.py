"""Rumor/leak videos show the rumored product's real leak pictures and never stock footage of random devices.

The fixture is the script of the "iPhone 20 Pro LEAKS" video: its narration spells numbers out ("iPhone twenty
Pro"), its only article picture of the rumored phone is a MacRumors render, and it carried Pexels clips of
"person holding modern sleek smartphone", "smartphone battery teardown inspection" and the like."""
import copy
import json
import os

import pytest

from agent.longform import match, media, news, research, usage, vision

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "longform_leak_iphone20_script.json")
RENDER = "https://images.macrumors.com/t/tmrvvR28gvbRXum6SxmipMJWjrw=/2500x/article-new/2026/12/iPhone-20-Pro-Nearly-Edge-to-Edge-Feature.jpg"
MAIN = "iPhone 20 Pro"
REAL_LIBRARY = media.library


@pytest.fixture
def script():
    with open(FIXTURE) as f:
        return json.load(f)


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    """No network, no keys, and the real data/longform_usage.json stays untouched."""
    monkeypatch.setattr(usage, "PATH", str(tmp_path / "usage.json"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(media, "_library_cache", {})
    monkeypatch.setattr(media, "library", lambda name, leak=False: [])
    monkeypatch.setattr(media, "openverse_search", lambda q: [])
    monkeypatch.setattr(media, "commons_search", lambda q: [])
    monkeypatch.setattr(media, "concept_render", lambda *a, **k: None)
    monkeypatch.setattr(media.PressPool, "matching", lambda self, name: [])


def _fake_fetch(monkeypatch, tmp_path):
    """Records every url the pool tries and hands back a fake picture for it."""
    tried = []

    def fetch(self, hit):
        tried.append(hit["url"])
        path = str(tmp_path / f"img_{len(tried)}.jpg")
        return {"type": "image", "path": path, "credit": hit["credit"], "url": hit["url"],
                "source_page": hit.get("page", ""), "alt": hit.get("alt", ""), "whole": False}

    monkeypatch.setattr(media._Pools, "_fetch", fetch)
    return tried


def _stock_queries(monkeypatch):
    queries = []

    def stock(query, path):
        queries.append(query)
        return {"type": "video", "path": path, "credit": "Pexels: x"}

    monkeypatch.setattr(media, "stock_clip", stock)
    return queries


def _visuals(script):
    return [v for ch in script["chapters"] for v in ch["visuals"]]


# ---------------------------------------------------------------- matching ---

@pytest.mark.parametrize("narration,expected", [
    ("MacRumors says the iPhone twenty Pro gets a titanium plateau.", True),
    ("Apple switched to titanium on the iPhone fifteen Pro, kept it on the sixteen Pro.", False),
    ("Orders for twenty twenty-seven surge, and thirty percent more titanium powder.", False),
    ("The iPhone ten launched alongside the iPhone eight.", False),
    ("Apple skips the iPhone nineteen Pro or sells the iPhone twenty Pro.", True),
    ("The twentieth anniversary of the iPhone.", False),
    ("The iPhone 20 Pro leaks.", True),
])
def test_spelled_out_model_numbers_count_as_naming_the_model(narration, expected):
    assert match.mentioned(MAIN, narration) is expected


@pytest.mark.parametrize("text,ok", [
    ("Sketchy suggestion of ceramic iPhone 20 Pro | Render shown", True),
    ("iphone-20-pro-dummy-leak.jpg", True),
    ("iPhone 11 pro note 20 | iPhone 11 pro galaxy note 20", False),
    ("a20-pro-chip-iphone-18-pro-keynote", False),
    ("iphone-19-pro-20-anniversary-max", False),
    ("iPhone 20th anniversary concept Pro", False),
    ("iphone20pro-leak-render.jpg", True),
])
def test_other_numbers_near_the_family_word_are_not_the_model(text, ok):
    assert match.matches(MAIN, text) is ok


def test_size_first_captions_still_match():
    assert match.matches("iPad Pro 13", "13-inch iPad Pro with M5")
    assert match.matches("MacBook Pro 14 M5", "14-inch MacBook Pro M5")
    assert not match.matches("iPad Pro 13", "11-inch iPad Pro with M5")


def test_spoken_numbers_do_not_confuse_models():
    assert match.mentioned("iPhone 10", "the iPhone ten launched alongside the iPhone eight")
    assert not match.mentioned("iPhone 20 Pro", "the iPhone ten launched in twenty seventeen")
    assert match.mentioned("Samsung Galaxy S26 Ultra", "The Galaxy S twenty six Ultra dims a lot.")
    assert not match.mentioned("Samsung Galaxy S30 Ultra", "It gets thirty percent brighter.")
    # Shared words ("titanium", "iPhone") must not make a sentence about one model a mention of another.
    assert not match.mentioned("Titanium iPhone 15 Pro", "that futuristic quad-curved titanium iPhone twenty Pro")
    assert match.mentioned("Titanium iPhone 15 Pro", "Apple used titanium on the iPhone fifteen Pro")


@pytest.mark.parametrize("query", [
    "person holding modern sleek smartphone outdoors", "smartphone battery teardown inspection",
    "hands typing comment on smartphone screen", "typing on laptop", "person using phone", "iPhone unboxing",
    "android tablet closeup", "smartwatch on wrist", "gadget review desk", "Tech closeup", "technology closeup"])
def test_device_queries_are_recognised(query):
    assert match.is_device_query(query)


@pytest.mark.parametrize("query", [
    "industrial 3D metal printing machine in factory", "electronics assembly line semiconductor manufacturing",
    "modern office team meeting", "people watching a sunset", "abstract light streaks", "ChatGPT Mac App"])
def test_generic_queries_are_not_devices(query):
    assert not match.is_device_query(query)


def test_leak_pictures_without_the_model_number_in_their_caption():
    ctx = "iPhone 20 Pro Could Feature Titanium Camera Plateau"
    assert match.leak_shot(MAIN, "Leaked iPhone render | iphone back leak", "", ctx)
    assert not match.leak_shot(MAIN, "Titanium iPhone 15 Pro", "", ctx)          # last year's phone
    assert not match.leak_shot(MAIN, "Leaked iPhone render", "", "Galaxy S27 news")  # another story
    assert not match.leak_shot(MAIN, "Apple Store in Paris", "", ctx)            # not a leak picture


# ------------------------------------------------------------- no stock devices ---

def test_stock_clip_refuses_device_queries(monkeypatch):
    monkeypatch.setattr(media.config, "PEXELS_API_KEY", "key")

    def boom(*a, **k):
        raise AssertionError("Pexels was called")

    monkeypatch.setattr(media.requests, "get", boom)
    assert media.stock_clip("person holding modern sleek smartphone", "x.mp4") is None


def test_device_stock_never_reaches_stock_clip(script, tmp_path, monkeypatch):
    _fake_fetch(monkeypatch, tmp_path)
    queries = _stock_queries(monkeypatch)
    media.resolve(script, str(tmp_path))
    assert queries and not any(match.is_device_query(q) for q in queries)
    assert "industrial 3D metal printing machine in factory" in queries           # generic b-roll stays


def test_device_stock_becomes_the_rumored_product_or_goes(script):
    changed = media.drop_device_stock(script)
    assert changed == 3
    stock = [v for v in _visuals(script) if v["kind"] == "stock"]
    assert not any(match.is_device_query(v["query"]) for v in stock)
    swapped = [v for v in _visuals(script) if v.get("product") == MAIN]
    assert len(swapped) == 3 and all(v["kind"] == "concept" and v["prompt"] for v in swapped)
    assert swapped[0]["say"] == "biggest hardware overhaul since the iPhone ten"


def test_device_stock_is_removed_when_the_product_is_not_the_subject():
    script = {"product": "Pixel 11", "chapters": [{
        "narration": "Reviewers like the screen. Nothing else changed.",
        "claims": [{"status": "confirmed"}],
        "visuals": [{"kind": "stock", "query": "hands holding smartphone", "say": "like the screen"},
                    {"kind": "stat", "value": "1"}]}]}
    assert media.drop_device_stock(script) == 1
    assert [v["kind"] for v in script["chapters"][0]["visuals"]] == ["stat"]


def test_repair_replaces_device_stock_and_stand_ins_show_no_devices(script):
    images = script["images"]
    narration = script["chapters"][0]["narration"]
    broken = {"chapters": [{"narration": narration, "claims": [{"status": "rumor"}], "visuals": [
        {"kind": "stock", "query": "person holding modern sleek smartphone outdoors", "say": "biggest hardware overhaul"},
        {"kind": "table"}, {"kind": "table"}]}]}
    notes = []
    fixed = research.repair(broken, images, notes, product=MAIN, always=True)
    visuals = fixed["chapters"][0]["visuals"]
    assert visuals[0]["kind"] == "concept" and visuals[0]["product"] == MAIN
    assert not any(v["kind"] == "stock" and match.is_device_query(v["query"]) for v in visuals)
    assert all(not match.is_device_query(q) for q in research.FALLBACK_QUERIES)


def test_repair_keeps_the_video_product_in_chapters_that_never_name_it(script):
    ch = {"narration": "Apple builds many Pro models.", "visuals": [
        {"kind": "concept", "product": MAIN, "prompt": MAIN, "say": "Apple builds many"}]}
    fixed = research.repair({"chapters": [ch], "product": MAIN}, [], product=MAIN)
    assert fixed["chapters"][0]["visuals"][0]["product"] == MAIN
    problems = research._check_visual(ch["visuals"][0], ch["narration"], [], "chapter 0", "", MAIN)
    assert problems == []
    assert research._check_visual(ch["visuals"][0], ch["narration"], [], "chapter 0", "", "")


def test_validation_flags_device_stock_queries(script):
    v = {"kind": "stock", "query": "person using smartphone"}
    script["chapters"][0]["visuals"].append(v)
    problems = research.validate(script, {s["url"] for s in script["sources"]}, 5)
    assert any("would show devices" in p for p in problems)


# --------------------------------------------------------- the rumored product ---

def test_spelled_out_product_gets_concept_cuts(script):
    added = media.auto_cut(script)
    cuts = [v for v in _visuals(script) if v.get("auto") and v["product"] == MAIN]
    assert len(cuts) == 4 and added >= 4 and all(v["kind"] == "concept" for v in cuts)


def test_product_unnamed_in_the_narration_still_gets_a_cut():
    script = {"product": MAIN, "chapters": [{"narration": "Apple plans a big redesign next year.", "visuals": []}]}
    assert media.auto_cut(script) == 1
    v = script["chapters"][0]["visuals"][0]
    assert v["kind"] == "concept" and v["product"] == MAIN and v["auto"]


def test_macrumors_render_is_in_the_pool_candidates(script, tmp_path, monkeypatch):
    pools = media._Pools(script, str(tmp_path))
    urls = [c["url"] for c in pools.candidates(MAIN, leak=True)]
    assert urls[0] == RENDER
    assert not any("Titanium-iPhone-15-Pro" in u for u in urls)                   # last year's phone stays out


def test_pool_for_the_rumored_product_is_gathered(script, tmp_path, monkeypatch):
    tried = _fake_fetch(monkeypatch, tmp_path)
    _stock_queries(monkeypatch)
    media.resolve(script, str(tmp_path))
    assert RENDER in tried
    concepts = [v for v in _visuals(script) if v.get("product") == MAIN and v["kind"] == "concept"]
    assert concepts and all(v["asset"]["url"] == RENDER for v in concepts[:2])


def test_leak_search_terms_and_caption_filter(monkeypatch):
    searched = []
    rows = {"": [{"url": "https://a/s1.jpg", "alt": "iPhone 20 Pro hands-on", "credit": "c"}],
            "leak": [{"url": "https://a/leak_case.jpg", "alt": "iPhone 20 Pro case leak", "credit": "c"},
                     {"url": "https://a/s2.jpg", "alt": "iPhone 20 Pro deal price", "credit": "c"}],
            "dummy": [{"url": "https://a/dummy.jpg", "alt": "iPhone 20 Pro dummy vs iPhone 18 Pro", "credit": "c"}]}

    def wp_media(site, term):
        searched.append(term)
        kind = next((k for k in rows if k and term.endswith(" " + k)), "")
        return rows.get(kind, [])

    monkeypatch.setattr(media, "library", REAL_LIBRARY)      # the autouse stub hides it
    monkeypatch.setattr(media.usage, "take", lambda *a, **k: None)
    monkeypatch.setattr(news, "MEDIA_LIBRARIES", ("one.example",))
    monkeypatch.setattr(news, "wp_media", wp_media)
    monkeypatch.setattr(media, "_library_cache", {})
    leak = media.library(MAIN, leak=True)
    assert {"iPhone 20 Pro", "iPhone 20 Pro leak", "iPhone 20 Pro render", "iPhone 20 Pro dummy",
            "iPhone 20 Pro CAD"} <= set(searched)
    urls = [r["url"] for r in leak]
    assert urls[:2] == ["https://a/leak_case.jpg", "https://a/dummy.jpg"]           # leaks first, soft words forgiven
    assert "https://a/s2.jpg" not in urls and "https://a/s1.jpg" in urls          # deals still out
    searched.clear()
    media._library_cache.clear()
    media.library(MAIN)
    assert searched == ["iPhone 20 Pro"]                                          # a released model: one search


def test_vision_keeps_leaked_dummies():
    assert vision.keep({"kind": "dummy", "device": True})
    assert vision.keep({"kind": "cad", "device": True})
    assert not vision.keep({"kind": "accessory", "device": True})
    assert not vision.keep({"kind": "screenshot", "device": True})


# ------------------------------------------------------------------ repeats ---

def _tiny_pool_script():
    narration = "The iPhone 20 Pro leaks look wild. The iPhone 20 Pro has a plateau. The iPhone 20 Pro goes eSIM."
    return {"product": MAIN, "brand": "Apple", "images": [], "chapters": [{
        "narration": narration, "claims": [{"status": "rumor"}], "visuals": [
            {"kind": "concept", "product": MAIN, "prompt": MAIN, "say": "The iPhone 20 Pro leaks look wild"},
            {"kind": "concept", "product": MAIN, "prompt": MAIN, "say": "The iPhone 20 Pro has a plateau"},
            {"kind": "concept", "product": MAIN, "prompt": MAIN, "say": "The iPhone 20 Pro goes eSIM"},
            {"kind": "concept", "product": MAIN, "prompt": MAIN, "say": "The iPhone 20 Pro leaks"}]}]}


def test_repeat_limit_never_searches_pexels_for_a_product_name(tmp_path, monkeypatch):
    script = _tiny_pool_script()
    only = {"type": "image", "path": str(tmp_path / "only.jpg"), "credit": "Image: macrumors.com", "url": RENDER}
    monkeypatch.setattr(media._Pools, "gather", lambda self, names, rumored=frozenset():
                        self.pools.__setitem__(self.key(MAIN), [only]))
    queries = _stock_queries(monkeypatch)
    media.resolve(script, str(tmp_path))
    assert queries == []
    visuals = script["chapters"][0]["visuals"]
    shown = [v for v in visuals if v.get("asset")]
    assert [v["kind"] for v in shown] == ["concept"] * media.MAX_REPEATS
    assert all(v["asset"] is only for v in shown)
    cards = [v for v in visuals if v["kind"] == "card"]
    assert cards and all(v["title"] == MAIN and v["label"] == "RUMORED" for v in cards)


def test_automatic_cuts_beyond_the_repeat_limit_are_dropped(tmp_path, monkeypatch):
    script = _tiny_pool_script()
    script["chapters"][0]["visuals"] = []
    only = {"type": "image", "path": str(tmp_path / "only.jpg"), "credit": "Image: macrumors.com", "url": RENDER}
    monkeypatch.setattr(media._Pools, "gather", lambda self, names, rumored=frozenset():
                        self.pools.__setitem__(self.key(MAIN), [only]))
    queries = _stock_queries(monkeypatch)
    media.resolve(script, str(tmp_path))
    visuals = script["chapters"][0]["visuals"]
    assert queries == []
    assert len(visuals) == media.MAX_REPEATS and all(v["kind"] == "concept" and v["asset"] is only for v in visuals)


def test_too_few_leak_pictures_means_graphics_and_a_name_card_not_phones(script, tmp_path, monkeypatch):
    script["images"] = []
    monkeypatch.setattr(media, "_download", lambda *a, **k: None)
    queries = _stock_queries(monkeypatch)
    media.resolve(script, str(tmp_path))
    assert not any(match.is_device_query(q) for q in queries)
    visuals = _visuals(script)
    assert not any(v.get("asset") and v["kind"] == "stock" and match.is_device_query(v.get("query", "")) for v in visuals)
    assert any(v["kind"] == "card" and v["title"] == MAIN for v in visuals)
    assert any(v["kind"] in ("stat", "list", "bars", "timeline", "table", "keyword", "meter") for v in visuals)
