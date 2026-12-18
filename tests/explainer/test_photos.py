import copy

from agent.explainer import photos, schema
from agent.longform import media


def test_license_filter_keeps_only_reusable_licences():
    ok = {"Public domain": "Public domain", "CC0": "CC0", "CC BY 4.0": "CC BY 4.0", "CC BY-SA 3.0": "CC BY-SA 3.0",
          "BY-SA 2.0": "CC BY-SA 2.0", "PDM 1.0": "Public domain", "CC BY-SA 3.0 de": "CC BY-SA 3.0"}
    for raw, label in ok.items():
        assert photos.license_label(raw) == label
    for raw in ("CC BY-NC 2.0", "CC BY-ND 4.0", "CC BY-NC-SA 3.0", "GFDL", "Fair use", "", "All rights reserved"):
        assert photos.license_label(raw) is None


def cand(url, license="CC BY 4.0", width=1600, title="T"):
    return {"url": url, "page": "p/" + url, "title": title, "author": "A", "license": license, "width": width}


def stub_search(monkeypatch, table):
    monkeypatch.setattr(media, "commons_search", lambda q, limit=6: table.get(q, []))
    monkeypatch.setattr(media, "openverse_search", lambda q, limit=6: [])


def test_candidates_drop_bad_licences_and_prefer_wide_images(monkeypatch):
    stub_search(monkeypatch, {"Jensen Huang 2024": [cand("a", "CC BY-NC 2.0"), cand("b", width=900), cand("c", width=2000)]})
    got = photos.candidates("Jensen Huang 2024", set())
    assert [c["url"] for c in got] == ["c", "b"]


def small_edl(edl, n_photos):
    """The fixture trimmed to its photo beats' neighbours is not needed: resolve() only reads the beats."""
    return copy.deepcopy(edl)


class FakeBudget:
    def __init__(self, picker):
        self.calls, self.picker = [], picker

    def generate(self, label, prompt, **kw):
        self.calls.append((label, len(kw["images"])))
        return [{"id": n, **self.picker(n)} for n in range(len(kw["images"]))]


def fake_thumbs(monkeypatch):
    monkeypatch.setattr(media, "_download", lambda url, path: path)
    monkeypatch.setattr(photos.vision, "thumb", lambda path: b"jpeg")


def test_resolve_uses_batched_vision_and_fills_assets_and_credits(edl, monkeypatch, tmp_path):
    fake_thumbs(monkeypatch)
    table = {}
    for b in schema.beats(edl):
        v = b["visual"]
        if v["type"] == "photo":
            table[v["query"]] = [cand(f"{v['query']}-1"), cand(f"{v['query']}-2")]
    stub_search(monkeypatch, table)
    budget = FakeBudget(lambda n: {"match": n % 2 == 0, "quality": 4})
    log = photos.resolve(edl, budget, str(tmp_path))
    assert log == []
    assert len(budget.calls) == 1 and budget.calls[0][1] == 16            # 8 beats x 2 candidates in ONE call
    ph = [b["visual"] for b in schema.beats(edl) if b["visual"]["type"] == "photo"]
    assert len(ph) == 8 and all(v["asset"].startswith("photo_") and v["credit"]["license"] for v in ph)
    assert all(v["url"].endswith("-1") for v in ph)                      # the matching candidate was picked


def test_vision_batches_stay_at_24_pictures_a_call(edl, monkeypatch, tmp_path):
    fake_thumbs(monkeypatch)
    flat = schema.beats(edl)
    for i, b in enumerate(flat):                      # 30 photo beats x 3 candidates = 90 pictures
        if b["visual"]["type"] != "photo" and i % 2 == 0 and i < 60:
            b["visual"] = {"type": "photo", "query": f"Famous place {i}"}
    stub_search(monkeypatch, {b["visual"]["query"]: [cand(f"{i}-{k}") for k in range(3)]
                              for i, b in enumerate(flat) if b["visual"]["type"] == "photo"})
    budget = FakeBudget(lambda n: {"match": True, "quality": 3})
    photos.resolve(edl, budget, str(tmp_path))
    assert all(n <= photos.BATCH for _, n in budget.calls)
    assert len(budget.calls) <= photos.MAX_VISION_CALLS


def test_a_photo_nobody_matches_becomes_a_motion_graphic(edl, monkeypatch, tmp_path):
    fake_thumbs(monkeypatch)
    stub_search(monkeypatch, {})        # nothing found anywhere
    log = photos.resolve(edl, FakeBudget(lambda n: {"match": True}), str(tmp_path))
    assert len(log) == 8 and all("used" in line for line in log)
    flat = schema.beats(edl)
    assert not any(b["visual"]["type"] == "photo" for b in flat)
    for a, b in zip(flat, flat[1:]):
        assert schema.visual_key(a["visual"]) != schema.visual_key(b["visual"])


def test_without_a_vision_budget_the_first_licensed_candidate_is_used(edl, monkeypatch, tmp_path):
    table = {b["visual"]["query"]: [cand("first-" + b["visual"]["query"])] for b in schema.beats(edl)
             if b["visual"]["type"] == "photo"}
    stub_search(monkeypatch, table)
    photos.resolve(edl, None, str(tmp_path))
    assert sum(1 for b in schema.beats(edl) if b["visual"].get("url")) == 8


def test_the_same_image_is_not_used_twice(edl, monkeypatch, tmp_path):
    same = [cand("only-one")]
    stub_search(monkeypatch, {b["visual"]["query"]: same for b in schema.beats(edl) if b["visual"]["type"] == "photo"})
    photos.resolve(edl, None, str(tmp_path))
    urls = [b["visual"].get("url") for b in schema.beats(edl) if b["visual"].get("url")]
    assert urls == ["only-one"]


def test_beats_whose_thumbnails_could_not_be_fetched_keep_their_first_licensed_photo(edl, monkeypatch, tmp_path):
    """One Wikimedia 429 mid-run must not turn the remaining photo beats into motion graphics."""
    refused = {"RIVA 128 GPU", "Xbox original console", "Nvidia H100"}
    monkeypatch.setattr(media, "_download", lambda url, path: None if any(q in url for q in refused) else path)
    monkeypatch.setattr(photos.vision, "thumb", lambda path: b"jpeg")
    table = {b["visual"]["query"]: [cand(b["visual"]["query"] + "-1")] for b in schema.beats(edl)
             if b["visual"]["type"] == "photo"}
    stub_search(monkeypatch, table)
    log = photos.resolve(edl, FakeBudget(lambda n: {"match": True, "quality": 3}), str(tmp_path))
    ph = [b["visual"] for b in schema.beats(edl) if b["visual"]["type"] == "photo"]
    assert len(ph) == 8 and all(v.get("url") for v in ph)
    assert sum("could not be checked" in line for line in log) == 3


def test_a_vision_call_that_fails_part_way_keeps_the_earlier_verdicts(edl, monkeypatch, tmp_path):
    fake_thumbs(monkeypatch)
    monkeypatch.setattr(photos, "BATCH", 4)
    stub_search(monkeypatch, {b["visual"]["query"]: [cand(b["visual"]["query"] + "-1"), cand(b["visual"]["query"] + "-2")]
                              for b in schema.beats(edl) if b["visual"]["type"] == "photo"})

    class Flaky(FakeBudget):
        def generate(self, label, prompt, **kw):
            if self.calls:
                raise RuntimeError("quota")
            return super().generate(label, prompt, **kw)
    photos.resolve(edl, Flaky(lambda n: {"match": False}), str(tmp_path))
    # first batch judged 2 beats (both candidates rejected -> motion graphic); the other 6 kept unchecked photos
    assert sum(1 for b in schema.beats(edl) if b["visual"]["type"] == "photo") == 6
