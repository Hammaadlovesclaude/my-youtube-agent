import copy

from agent.explainer import schema


def test_fixture_is_valid_with_only_warnings(edl):
    errors, warnings = schema.validate(schema.normalize(edl))
    assert errors == []
    assert any("photos are" in w for w in warnings)      # 16% < 20%: a warning, not an error


def photo(q="Jensen Huang 2024"):
    return {"type": "photo", "query": q}


def beats(edl):
    return schema.beats(edl)


def test_blender_beats_get_asset_names_per_template(edl):
    schema.normalize(edl)
    names = [b["visual"]["asset"] for b in beats(edl) if b["visual"]["type"] == "blender"]
    assert len(names) == len(set(names))
    assert "chip_hero_1" in names and "chip_hero_alt_1" in names


def errors_of(edl):
    return schema.validate(schema.normalize(edl))[0]


def test_word_count_limits(edl):
    short = copy.deepcopy(edl)
    for b in beats(short):
        b["say"] = " ".join(b["say"].split()[:6])
    assert any("words in the narration" in e for e in errors_of(short))
    long = copy.deepcopy(edl)
    for b in beats(long):
        b["say"] += " " + "word " * 15
    assert any("words in the narration" in e for e in errors_of(long))


def test_photo_floor_is_soft_above_five_and_hard_below(edl):
    flat = beats(edl)
    photos = [b for b in flat if b["visual"]["type"] == "photo"]
    assert len(photos) == 8
    for b in photos[4:]:          # leave 4 photo beats
        b["visual"] = {"type": "mg", "kind": "headline", "text": "x"}
    errors = errors_of(edl)
    assert any("only 4 photo beats" in e for e in errors)


def test_five_photo_beats_pass_with_a_warning(edl):
    for b in [b for b in beats(edl) if b["visual"]["type"] == "photo"][5:]:
        b["visual"] = {"type": "mg", "kind": "counter", "to": 5, "label": "x"}
    # the replacement mg beats may now repeat a kind; only the photo rule matters here
    errors, warnings = schema.validate(schema.normalize(edl))
    assert not any("photo beats" in e for e in errors)
    assert any("photos are" in w for w in warnings)


def test_a_third_photos_is_no_warning(edl):
    flat = beats(edl)
    n = 0
    for i, b in enumerate(flat):
        if i % 3 == 0 and b["visual"]["type"] == "mg" and b["visual"]["kind"] not in ("end_card", "recap"):
            b["visual"] = photo(f"Place number {i} building")
            n += 1
    _, warnings = schema.validate(schema.normalize(edl))
    assert not any("photos are" in w for w in warnings)


def test_generic_photo_query_is_rejected(edl):
    next(b for b in beats(edl) if b["visual"]["type"] == "photo")["visual"] = photo("technology")
    assert any("too generic" in e for e in errors_of(edl))


def test_same_visual_kind_twice_in_a_row_is_an_error(edl):
    flat = beats(edl)
    flat[1]["visual"] = copy.deepcopy(flat[0]["visual"])
    assert any("twice in a row" in e for e in schema.validate(edl)[0])   # the validator still flags it
    if flat[0]["visual"]["type"] == "mg":
        assert not any("twice in a row" in e for e in errors_of(edl))      # normalize fixes graphics itself


def test_two_photos_in_a_row_count_as_a_repeat(edl):
    flat = beats(edl)
    flat[1]["visual"] = photo("Jensen Huang 2024")
    flat[0]["visual"] = photo("Nvidia headquarters building")
    assert any("twice in a row" in e for e in errors_of(edl))


def test_a_3d_template_at_most_twice(edl):
    tpl = [b for b in beats(edl) if b["visual"]["type"] == "blender"]
    for b in tpl[:3]:
        b["visual"] = {"type": "blender", "template": "chip_hero", "params": {}}
    # keep the no-repeat rule out of the way
    assert any("used 3 times" in e for e in schema.validate(edl)[0])     # the validator still guards it
    assert not any("used 3 times" in e for e in errors_of(edl))        # normalize caps it instead of failing


def test_unknown_template_and_bad_params(edl):
    tpl = [b for b in beats(edl) if b["visual"]["type"] == "blender"]
    tpl[0]["visual"] = {"type": "blender", "template": "teapot"}
    tpl[1]["visual"]["params"] = {"accent": "puce", "variant": 7}
    errors = errors_of(edl)
    assert any("unknown 3D template" in e for e in errors)
    assert any("accent must be" in e for e in errors) and any("variant must be" in e for e in errors)


def test_mg_needs_its_parameters(edl):
    big = next(b for b in beats(edl) if b["visual"].get("kind") == "big_number")
    del big["visual"]["label"]
    assert any("big_number needs 'label'" in e for e in errors_of(edl))


def test_too_many_3d_beats(edl):
    flat = beats(edl)
    for i, b in enumerate(flat[:-2]):
        if i % 2 == 0:
            b["visual"] = {"type": "blender", "template": list(schema.registry.TEMPLATES)[i % 14], "params": {}}
    assert any("3D beats; at most 8" in e for e in schema.validate(edl)[0])
    assert not any("3D beats" in e for e in errors_of(edl))


def test_missing_ending_and_metadata(edl):
    edl["chapters"][-1]["beats"][-1]["visual"] = {"type": "mg", "kind": "headline", "text": "bye"}
    del edl["thumbnail_text"]
    errors = errors_of(edl)
    assert any("end_card" in e for e in errors) and any("thumbnail_text" in e for e in errors)


def test_chapter_count(edl):
    edl["chapters"] = edl["chapters"][:5]
    assert any("chapters: need" in e for e in errors_of(edl))


def test_long_beats_are_flagged(edl):
    flat = beats(edl)
    flat[5]["say"] = "One. Two. Three. Four."
    assert any("4 sentences" in e for e in errors_of(edl))


def test_fallback_visual_uses_the_beats_own_words_and_avoids_neighbours():
    say = "In 1996, Huang laid off 40 percent of staff."
    v = schema.fallback_visual(say, None, None)
    assert v["kind"] == "big_number" and v["value"].startswith("40")
    v2 = schema.fallback_visual(say, {"type": "mg", "kind": "big_number"}, None)
    assert v2["kind"] == "date_stamp" and v2["date"] == "1996"
    v3 = schema.fallback_visual("A quiet moment passes.", {"type": "mg", "kind": "headline"}, None)
    assert v3["kind"] == "title_card"
