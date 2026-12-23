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
    assert any("too generic" in e for e in schema.validate(edl)[0])
    assert errors_of(edl) == [] and schema.auto_fixed(edl)                 # normalize swaps in a graphic and says so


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
    assert any("twice in a row" in e for e in schema.validate(edl)[0])
    assert not any("twice in a row" in e for e in errors_of(edl))          # photos to spare: one becomes a graphic


def test_a_photo_repeat_stays_an_error_when_there_are_no_photos_to_spare(edl):
    flat = beats(edl)
    for b in [b for b in flat if b["visual"]["type"] == "photo"][4:]:
        b["visual"] = {"type": "mg", "kind": "counter", "to": 5, "label": "x"}
    flat[0]["visual"], flat[1]["visual"] = photo("Nvidia headquarters building"), photo("Jensen Huang 2024")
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
    errors = schema.validate(edl)[0]
    assert errors_of(copy.deepcopy(edl)) == []
    assert any("unknown 3D template" in e for e in errors)
    assert any("accent must be" in e for e in errors) and any("variant must be" in e for e in errors)


def test_mg_needs_its_parameters(edl):
    big = next(b for b in beats(edl) if b["visual"].get("kind") == "big_number")
    del big["visual"]["label"]
    assert any("big_number needs 'label'" in e for e in schema.validate(edl)[0])
    assert errors_of(edl) == []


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
    errors = schema.validate(edl)[0]
    assert any("thumbnail_text" in e for e in errors_of(copy.deepcopy(edl)))   # nothing to mend that from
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


# --- the slips that lost the videos of 2026-12-21 to 23 ---

def test_a_silent_end_card_gets_the_closing_line(edl):
    """Runs of 2026-12-22 died on "chapter 6 beat 2 needs say and visual"."""
    edl["chapters"][-1]["beats"][-1]["say"] = ""
    assert errors_of(edl) == [] and beats(edl)[-1]["say"] == schema.END_LINE


def test_beats_without_a_visual_are_mended_and_empty_ones_dropped(edl):
    n = len(beats(edl))
    del edl["chapters"][2]["beats"][1]["visual"]
    edl["chapters"][3]["beats"].insert(1, {"visual": {"type": "mg", "kind": "headline", "text": "x"}})
    edl["chapters"][3]["beats"].insert(1, "nonsense")
    errors, warnings = schema.validate(schema.normalize(edl))
    assert errors == [] and len(beats(edl)) == n
    assert any("1 visuals, 2 empty beats dropped" in w for w in warnings)


def test_a_missing_recap_is_built_from_the_chapter_titles(edl):
    """Run 50806052317: "the final chapter must contain a recap"."""
    titles = [c["title"] for c in edl["chapters"]]
    for b in edl["chapters"][-1]["beats"]:
        if b["visual"].get("kind") == "recap":
            b["visual"] = {"type": "mg", "kind": "headline", "text": "x"}
    assert errors_of(edl) == []
    recap = next(b for b in edl["chapters"][-1]["beats"] if b["visual"].get("kind") == "recap")
    assert set(recap["visual"]["items"]) <= set(titles) and 3 <= len(recap["visual"]["items"]) <= 6


def test_a_missing_end_card_is_added_and_an_early_one_replaced(edl):
    edl["chapters"][-1]["beats"].pop()
    edl["chapters"][1]["beats"][0]["visual"] = {"type": "mg", "kind": "end_card"}
    assert errors_of(edl) == []
    assert [b["visual"].get("kind") for b in beats(edl)].count("end_card") == 1


def test_a_script_with_many_broken_beats_still_fails(edl):
    flat = beats(edl)
    for b in flat[1:-3:4]:
        b["visual"] = {}
    assert any("without a usable visual" in e for e in errors_of(edl))


def test_numbers_written_as_text_are_accepted(edl):
    beats(edl)[3]["visual"] = {"type": "mg", "kind": "milestones", "unit": "$T", "points": [[2023, "1"], ["2024", "2.5"], ["2025", 5]]}
    assert errors_of(edl) == [] and beats(edl)[3]["visual"]["points"] == [["2023", 1], ["2024", 2.5], ["2025", 5]]


def test_normalize_changes_nothing_on_a_second_pass(edl):
    del edl["chapters"][2]["beats"][1]["visual"]
    once = copy.deepcopy(schema.normalize(edl))
    assert schema.normalize(edl) == once


def test_a_fallback_exists_whatever_the_neighbours_are():
    """Run 50639874084: a photo between a headline and a title card became a second title card."""
    v = schema.fallback_visual("A quiet moment passes in the old lab.", {"type": "mg", "kind": "headline"},
                               {"type": "mg", "kind": "title_card"})
    assert v["kind"] == "code_typing" and schema.visual_problems(v) == []


def test_the_word_floor_is_six_minutes():
    for words, seconds in ((1027, 517.8), (1103, 579.4)):       # the first two uploads
        assert schema.WORDS_HARD[0] * seconds / words >= 360


def test_gemini_shapes_know_every_graphic_parameter():
    props = schema.visual_schema()["properties"]
    assert {k for spec in schema.MG_KINDS.values() for k in spec} <= set(props)
    assert set(props["kind"]["enum"]) == set(schema.MG_KINDS)


def test_a_beat_that_repeats_an_earlier_one_is_dropped(edl):
    """The first live script on the small model said the same sentence twice to reach the length."""
    say = beats(edl)[4]["say"] + " Processing separate inputs differently across their respective systems."
    beats(edl)[4]["say"] = say
    n = len(beats(edl))
    edl["chapters"][3]["beats"].insert(1, {"say": say.replace("differently", "very differently"), "visual": photo()})
    _, warnings = schema.validate(schema.normalize(edl))
    assert len(beats(edl)) == n and any("repeating an earlier one" in w for w in warnings)


def test_a_donut_needs_a_share(edl):
    b = beats(edl)[5]
    b["say"], b["visual"] = "It is now the fifth most visited website.", {"type": "mg", "kind": "donut", "value": 5, "label": "global rank"}
    schema.normalize(edl)
    assert b["visual"]["kind"] != "donut" and "donut" in b["auto"]


def test_a_cut_line_does_not_end_on_a_small_word():
    v = schema.fallback_visual("The firm that Huang ran was founded in a diner in San Jose", None, None)
    assert v["text"] == "The firm that Huang ran was founded"


def test_a_missing_caption_is_filled_and_the_graphic_kept(edl):
    b = beats(edl)[5]
    b["visual"] = {"type": "mg", "kind": "milestones", "points": [["2016", 1], ["2017", 2], ["2018", 3]]}
    c = beats(edl)[12]
    c["visual"] = {"type": "mg", "kind": "name_cards", "items": ["Jensen Huang"]}
    assert errors_of(edl) == [] and schema.auto_fixed(edl) == []
    assert b["visual"]["kind"] == "milestones" and c["visual"]["sub"] in c["say"]
