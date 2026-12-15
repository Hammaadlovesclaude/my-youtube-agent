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
