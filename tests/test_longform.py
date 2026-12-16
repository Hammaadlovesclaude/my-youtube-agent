"""Long-form pipeline: script validation, shot planning, usage caps, graphics."""
import copy
import json
import os

import pytest

from agent.longform import graphics, render, research, usage

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "longform_sample_script.json")


@pytest.fixture
def script():
    with open(FIXTURE) as f:
        return json.load(f)


def _urls(s):
    return {x["url"] for x in s["sources"]}


def test_fixture_is_valid(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    assert research.validate(script, _urls(script)) == []


def test_invented_source_url_is_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][0]["claims"][0]["url"] = "https://example.com/made-up"
    problems = research.validate(script, _urls(script))
    assert any("not a provided article URL" in p for p in problems)


def test_bad_status_and_table_shape_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][0]["claims"][0]["status"] = "probably"
    table = next(v for v in script["chapters"][1]["visuals"] if v["kind"] == "table")
    table["rows"][0].append("extra cell")
    problems = research.validate(script, _urls(script))
    assert any("status" in p for p in problems)
    assert any("table needs" in p for p in problems)


def test_word_budget_enforced(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "12")
    assert any("words" in p for p in research.validate(script, _urls(script)))


def test_markup_in_narration_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][2]["narration"] += " **Narrator:** (pause)"
    assert any("markup" in p for p in research.validate(script, _urls(script)))


@pytest.mark.parametrize("seconds", [8.0, 31.7, 75.25, 140.0])
def test_plan_covers_chapter_exactly(script, seconds):
    ch = copy.deepcopy(script["chapters"][1])
    for v in ch["visuals"]:
        if v["kind"] not in ("table", "stat"):
            v["asset"] = {"type": "image", "path": "x.jpg", "credit": "c"}
    ch["duration"] = seconds
    shots = render.plan_chapter(ch, 1)
    assert sum(s["duration"] for s in shots) == pytest.approx(seconds)
    assert all(s["duration"] > 0 for s in shots)
    media = [s for s in shots if s["kind"] == "media"]
    assert all(s["duration"] <= render.MAX_MEDIA_SHOT + 1e-6 for s in media)


def test_graphics_only_chapter_is_stretched(script):
    ch = {"title": "t", "duration": 20.0, "visuals": [{"kind": "stat", "value": "1", "label": "x"}]}
    shots = render.plan_chapter(ch, 0)
    assert sum(s["duration"] for s in shots) == pytest.approx(20.0)


def test_chapter_badge_uses_least_certain_claim(script):
    status, source = render.chapter_status(script["chapters"][3])
    assert status == "rumor"


def test_caption_chunks_tile_the_speech():
    ch = {"narration": "one two three four five six seven eight nine", "duration": 5.0}
    chunks = render._caption_chunks(ch)
    assert chunks[0]["start"] == 0
    for a, b in zip(chunks, chunks[1:]):
        assert a["end"] == pytest.approx(b["start"])
    assert chunks[-1]["end"] == pytest.approx(5.0 - 0.35)


def test_usage_caps(tmp_path, monkeypatch):
    monkeypatch.setattr(usage, "PATH", str(tmp_path / "u.json"))
    monkeypatch.setitem(usage.CAPS, "pexels", 2)
    usage.take("pexels")
    usage.take("pexels")
    with pytest.raises(usage.CapReached):
        usage.take("pexels")
    assert usage.used("pexels") == 2
    assert usage.remaining("pexels") == 0


def test_counter_keeps_format():
    assert graphics._counted("$399", 1.0) == "$399"
    assert graphics._counted("1,200 nits", 0.5) == "600 nits"
    assert graphics._counted("12.23mm", 1.0) == "12.23mm"
    assert graphics._counted("Gen 2", 1.0) == "Gen 2"


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
def test_graphics_emit_exact_frame_counts(size):
    spec = {"title": "T", "columns": ["A", "B", "C"], "rows": [["1", "2", "3"]]}
    assert sum(1 for _ in graphics.table_frames(spec, 0.5, size)) == 15
    assert sum(1 for _ in graphics.stat_frames({"value": "$5", "label": "x"}, 0.4, size)) == 12
    assert sum(1 for _ in graphics.title_frames(2, "Hello", 0.3, size)) == 9


def test_description_has_chapters_sources_and_disclaimer(script):
    meta = [{"title": c["title"], "start": i * 40.0} for i, c in enumerate(script["chapters"])]
    text = render.description(script, meta, ["AI concept render (Pollinations)"])
    assert "0:00 " in text and "0:40 " in text
    assert script["sources"][0]["url"] in text
    assert "CONCEPT RENDER" in text


def test_download_stops_asking_a_host_after_refusal(monkeypatch, tmp_path):
    import requests
    from agent.longform import media

    calls = []

    class Resp:
        status_code = 429

        def raise_for_status(self):
            raise requests.HTTPError("429", response=self)

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers["User-Agent"]))
        return Resp()

    monkeypatch.setattr(media.requests, "get", fake_get)
    monkeypatch.setattr(media, "HOST_SPACING", 0)
    monkeypatch.setattr(media, "_host_refused", set())
    monkeypatch.setattr(media, "_url_failed", set())
    a = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1280px-X.jpg"
    b = "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Y.jpg/1280px-Y.jpg"
    assert media._download(a, str(tmp_path / "a.jpg")) is None
    assert media._download(b, str(tmp_path / "b.jpg")) is None
    assert len(calls) == 1                      # host left alone after the 429
    assert calls[0][1].startswith("TechVideoAgent/")  # honest agent, not a browser


# ------------------------------------------------- showing the right thing ---

from agent.longform import match, media  # noqa: E402


@pytest.mark.parametrize("name,text,ok", [
    ("Samsung Galaxy S26 Ultra", "Samsung Galaxy S26 Ultra&#x27;s design and camera module", True),
    ("Samsung Galaxy S26 Ultra", "SAMSUNG_Galaxy_S24_Ultra.jpg", False),
    ("Samsung Galaxy S27 Ultra", "Leaked Galaxy S27 Pro CAD illustration", False),
    ("iPhone 17 Pro Max", "iPhone 17 Pro in Cosmic Orange", False),
    ("Fujifilm X-T6", "fujifilm-xt6-leak.jpg", True),
    ("Samsung Galaxy smartphone", "Samsung Galaxy S26 Ultra", False),   # no model: never matches
])
def test_exact_model_matching(name, text, ok):
    assert match.matches(name, text) is ok


def test_phrase_index_ignores_punctuation():
    text = "Now the camera bump. There\u2019s a smaller one, and it\'s 4.26 mm."
    assert match.phrase_index("theres a smaller one", text) == -1
    assert match.phrase_index("There's a smaller one", text) == text.index("There")
    assert match.phrase_index("it's 4.26 mm", text) > 0


def test_visual_of_unmentioned_model_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    v = script["chapters"][2]["visuals"][0]
    v["product"] = "Samsung Galaxy S24 Ultra"
    v.pop("image", None)
    assert any("never names" in p for p in research.validate(script, _urls(script)))


def test_generic_product_and_wrong_image_rejected(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    ch = script["chapters"][0]["visuals"]
    ch[0]["product"] = "Samsung smartphone display"
    s27 = next(v for v in ch if v.get("product") == "Samsung Galaxy S27 Ultra")
    s27["image"] = next(n for n, im in enumerate(script["images"]) if "S26" in im["alt"])
    problems = research.validate(script, _urls(script))
    assert any("exact model" in p for p in problems)
    assert any("not 'Samsung Galaxy S27 Ultra'" in p for p in problems)


def test_say_must_quote_the_narration(script, monkeypatch):
    monkeypatch.setenv("LONGFORM_MINUTES", "3")
    script["chapters"][1]["visuals"][0]["say"] = "words nobody says"
    assert any('"say"' in p for p in research.validate(script, _urls(script)))


def test_visuals_appear_when_their_words_are_spoken(script, monkeypatch):
    # the basic (Pillow) renderer draws stats as small badges over the footage
    monkeypatch.setattr(render, "FULLSCREEN_KINDS", ("table", "card"))
    ch = copy.deepcopy(script["chapters"][0])
    for v in ch["visuals"]:
        if v["kind"] not in ("table", "stat"):
            v["asset"] = {"type": "image", "path": "x.jpg", "credit": "c"}
    ch["duration"] = 30.0
    shots = render.plan_chapter(ch, 0)
    t, first_seen = 0.0, {}
    for s in shots:
        first_seen.setdefault(id(s.get("visual")), t)
        t += s["duration"]
    concept = next(v for v in ch["visuals"] if v["kind"] == "concept")
    spoken = render.time_at(ch, match.phrase_index(concept["say"], ch["narration"]))
    assert abs(first_seen[id(concept)] - spoken) < 0.6
    stat = next(v for v in ch["visuals"] if v["kind"] == "stat")
    badge = next(o for o in render.plan_overlays(ch) if o["spec"] is stat)
    assert abs(badge["start"] - render.time_at(ch, match.phrase_index(stat["say"], ch["narration"]))) < 0.6


def test_motion_mode_draws_stats_full_screen_at_their_words(script, monkeypatch):
    monkeypatch.setattr(render, "FULLSCREEN_KINDS", ("table", "card", "stat"))
    ch = copy.deepcopy(script["chapters"][0])
    for v in ch["visuals"]:
        if v["kind"] not in ("table", "stat"):
            v["asset"] = {"type": "image", "path": "x.jpg", "credit": "c"}
    ch["duration"] = 30.0
    shots = render.plan_chapter(ch, 0)
    stat = next(v for v in ch["visuals"] if v["kind"] == "stat")
    assert any(s["visual"] is stat and s["kind"] == "stat" for s in shots)
    assert render.plan_overlays(ch) == []
    assert sum(s["duration"] for s in shots) == pytest.approx(30.0)


def test_sentence_marks_drive_timing():
    ch = {"narration": "Short one. A much much longer second sentence here.", "duration": 10.35,
          "marks": [[0, 0.0], [11, 8.0]]}
    assert render.time_at(ch, 11) == pytest.approx(8.0)
    assert render.time_at(ch, 5) == pytest.approx(8.0 * 5 / 11)


def test_no_picture_means_name_card_not_another_device(script, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "_download", lambda *a, **k: None)
    monkeypatch.setattr(media, "openverse_search", lambda q: [])
    monkeypatch.setattr(media, "commons_search", lambda q: [])
    monkeypatch.setattr(media, "concept_render", lambda *a, **k: None)
    monkeypatch.setattr(media, "stock_clip", lambda *a, **k: None)
    monkeypatch.setattr(media.PressPool, "matching", lambda self, name: [])
    monkeypatch.setattr(media, "library", lambda name, leak=False: [])
    media.resolve(script, str(tmp_path))
    first = script["chapters"][0]["visuals"][0]
    assert first["kind"] == "card" and first["title"] == "Samsung Galaxy S26 Ultra"
    assert not any(v.get("asset") for ch in script["chapters"] for v in ch["visuals"])


def test_article_images_keep_their_descriptions():
    from agent.longform import news
    page = (
        '<meta property="og:title" content="Galaxy S27 Ultra leak">'
        '<meta property="og:image" content="https://x.com/up/Samsung-Galaxy-S26-Ultra-back-1200x675.jpg">'
        '<article><img src="https://secure.gravatar.com/avatar/1"><figure>'
        '<img src="/up/s27-cad.jpg" alt="Leaked Galaxy S27 Ultra CAD"><figcaption>Credit: OnLeaks</figcaption>'
        '</figure></article>')
    imgs = news.article_images(page, page, "https://x.com/a")
    assert [i["url"] for i in imgs] == ["https://x.com/up/Samsung-Galaxy-S26-Ultra-back.jpg",
                                        "https://x.com/up/s27-cad.jpg"]
    assert "S27" not in imgs[0]["alt"]                      # headline is not the photo's caption
    assert match.matches("Galaxy S27 Ultra", imgs[1]["alt"])


def test_vet_images_drops_documents(monkeypatch):
    from agent import llm
    imgs = [{"url": "https://x/a.jpg", "alt": "Galaxy Trio Charger"}, {"url": "https://x/b.jpg", "alt": "S27 Pro CAD"}]
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    from agent.longform import vision
    monkeypatch.setattr(vision, "thumb", lambda url: b"jpg")
    monkeypatch.setattr(llm, "generate", lambda *a, **k: [
        {"id": 0, "kind": "document", "shows": "FCC table"}, {"id": 1, "kind": "cad", "shows": "phone drawing"}])
    kept = research.vet_images(imgs)
    assert [i["url"] for i in kept] == ["https://x/b.jpg"] and kept[0]["seen"].startswith("cad")


def test_decimal_model_numbers_stay_whole():
    assert match.matches("Samsung Qi2 Magnet Charger", "New Samsung QI2 Charger")
    assert not match.matches("Charger Qi2.2", "Qi2 charger, 2 pack")


def test_pictures_change_every_few_seconds(script):
    ch = copy.deepcopy(script["chapters"][1])
    for v in ch["visuals"]:
        if v["kind"] not in ("table", "stat"):
            v["assets"] = [{"type": "image", "path": f"{v.get('product')}-{n}.jpg", "credit": "c"} for n in range(6)]
            v["asset"] = v["assets"][0]
    ch["duration"] = 40.0
    shots = render.plan_chapter(ch, 1)
    media_shots = [s for s in shots if s["kind"] == "media"]
    assert all(s["duration"] <= render.SHOT_SECONDS * 1.5 for s in media_shots)
    paths = [s["asset"]["path"] for s in media_shots]
    assert all(a != b for a, b in zip(paths, paths[1:]))      # never the same picture twice in a row
    assert len(set(paths)) >= 6
    assert sum(s["duration"] for s in shots if s["kind"] == "table") <= render.TABLE_MAX + 1e-6


def test_auto_cut_follows_the_products_named():
    script = {"product": "Samsung Galaxy S27 Ultra", "chapters": [{
        "narration": "The Galaxy S26 Ultra dims a lot. The S27 Ultra fixes it. Meanwhile the S26 Ultra stays.",
        "visuals": [{"kind": "product", "product": "Samsung Galaxy S26 Ultra", "say": "The Galaxy S26 Ultra dims"}]}]}
    added = media.auto_cut(script)
    names = [v["product"] for v in script["chapters"][0]["visuals"]]
    assert added == 2 and names == ["Samsung Galaxy S26 Ultra", "Samsung Galaxy S27 Ultra", "Samsung Galaxy S26 Ultra"]


def test_product_with_one_picture_does_not_hog_the_screen(script):
    ch = copy.deepcopy(script["chapters"][3])
    main = {"kind": "concept", "product": "Samsung Galaxy S27 Ultra",
            "assets": [{"type": "image", "path": f"s27-{n}.jpg", "credit": "c"} for n in range(5)]}
    for v in ch["visuals"]:
        if v["kind"] == "product":
            v["assets"] = [{"type": "image", "path": f"{v['product']}.jpg", "credit": "c"}]
            v["asset"] = v["assets"][0]
    ch["duration"] = 45.0
    shots = render.plan_chapter(ch, 3, fallback=main)
    t = run = longest = 0.0
    prev = None
    for s in shots:
        cur = s.get("asset", {}).get("path")
        run = run + s["duration"] if cur == prev or (cur and prev and cur.split("-")[0] == prev.split("-")[0] and "s27" not in cur) else s["duration"]
        if cur and "s27" not in cur:
            longest = max(longest, run)
        prev = cur
    assert longest <= render.SHOT_SECONDS * 2 + render.MIN_SHOT["media"] + 1e-6
    assert any("s27" in (s.get("asset") or {}).get("path", "") for s in shots)


def test_article_hosted_clips_are_picked_up_but_embeds_are_not():
    from agent.longform import news
    page = ('<meta property="og:title" content="Galaxy S27 Ultra privacy display test">'
            '<article><video src="/media/s27-ultra-privacy-test.mp4"></video>'
            '<iframe src="https://www.youtube.com/embed/abc"></iframe></article>')
    found = news.article_images(page, page, "https://x.com/a")
    assert [f["url"] for f in found] == ["https://x.com/media/s27-ultra-privacy-test.mp4"]
    assert found[0]["video"] and match.matches("Samsung Galaxy S27 Ultra", found[0]["alt"], found[0]["context"])


def test_repair_drops_wrong_photo_and_unnamed_product():
    from agent.longform import research
    narration = "The Apple Watch Ultra 4 adds a brighter screen and a longer battery this year for runners."
    script = {"chapters": [{"narration": narration, "visuals": [
        {"kind": "product", "product": "Apple Watch Ultra 4", "say": "brighter screen", "image": 0},
        {"kind": "product", "product": "Apple Watch Series 12", "say": "longer battery"},
        {"kind": "stat", "value": "36 h"},
    ]}]}
    images = [{"alt": "Siri recap screenshot", "url": "https://x/siri.jpg"}]
    visuals = research.repair(script, images)["chapters"][0]["visuals"]
    assert [v.get("product") for v in visuals] == ["Apple Watch Ultra 4", None]
    assert "image" not in visuals[0]


def test_repair_turns_modelless_product_into_stock():
    from agent.longform import research
    script = {"chapters": [{"narration": "The ChatGPT Mac App now reads your screen.", "visuals": [
        {"kind": "product", "product": "ChatGPT Mac App", "say": "reads your screen"}]}]}
    v = research.repair(script, [])["chapters"][0]["visuals"][0]
    assert v == {"kind": "stock", "query": "ChatGPT Mac App", "say": "reads your screen"}
