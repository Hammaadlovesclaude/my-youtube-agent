"""
What can be drawn. A *kind* is the JSON shape Gemini fills in (see data.py);
a *type* is one designed graphic for that kind; each type has several layout
`variants`. The planner picks type and variant with a seeded RNG.
"""
# type -> (kind, variants, minimum seconds on screen)
TYPES = {
    "title_kinetic": ("title", 3, 2.2),
    "table_ruled": ("table", 3, 4.0),
    "table_cards": ("table", 3, 4.0),
    "versus_bars": ("versus", 3, 4.0),
    "versus_columns": ("versus", 3, 4.0),
    "rank_bars": ("ranking", 3, 4.0),
    "rank_podium": ("ranking", 3, 4.0),
    "bars_columns": ("bars", 3, 4.0),
    "bars_lollipop": ("bars", 3, 4.0),
    "line_trend": ("line", 3, 4.0),
    "share_donut": ("share", 3, 4.0),
    "gauge_dial": ("gauge", 3, 3.5),
    "score_big": ("score", 3, 3.5),
    "sizes_overlay": ("sizes", 3, 3.5),
    "stat_giant": ("stat", 3, 3.0),
    "card_name": ("title", 3, 2.2),
    "timeline_rail": ("timeline", 3, 4.0),
    "timeline_steps": ("timeline", 3, 4.0),
    "price_tag": ("price", 3, 3.2),
    "tiers_cards": ("tiers", 3, 4.0),
    "proscons_split": ("proscons", 3, 4.5),
    "list_rows": ("list", 3, 4.0),
    "numbers_grid": ("numbers", 3, 4.0),
    "specs_sheet": ("specs", 3, 4.0),
    "matrix_ticks": ("matrix", 3, 4.5),
    "before_after": ("before_after", 3, 3.5),
    "quote_big": ("quote", 3, 3.5),
    "source_card": ("source", 3, 3.0),
    "countdown_tiles": ("countdown", 3, 3.5),
    "meter_scale": ("meter", 3, 3.5),
    "regions_map": ("regions", 3, 4.0),
    "keyword_slam": ("keyword", 3, 2.4),
    "callouts_leader": ("callouts", 3, 4.0),
    "score_ring": ("score", 3, 3.5),
    "gauge_bar": ("gauge", 3, 3.5),
    "bars_horizontal": ("bars", 3, 4.0),
    "rank_ladder": ("ranking", 3, 4.0),
    "versus_split": ("versus", 3, 4.0),
    "price_compare": ("price", 3, 3.2),
    "stat_counter": ("stat", 3, 3.0),
    "list_checklist": ("list", 3, 4.0),
    "timeline_vertical": ("timeline", 3, 4.0),
    "share_waffle": ("share", 3, 4.0),
    "share_treemap": ("share", 3, 4.0),
    "line_area": ("line", 3, 4.0),
}

KINDS = sorted({k for k, _, _ in TYPES.values()})


ALIAS = {"card": "title"}


def types_for(kind: str) -> list[str]:
    kind = ALIAS.get(kind, kind)
    return [t for t, (k, _, _) in TYPES.items() if k == kind]


def variants(type_: str) -> int:
    return TYPES[type_][1]


def min_seconds(kind: str) -> float:
    ts = types_for(kind)
    return max(TYPES[t][2] for t in ts) if ts else 2.5
