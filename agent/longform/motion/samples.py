"""Sample data per kind, used by the review renders and by the tests."""
SAMPLES = {
    "title": {"title": "The price nobody expected", "kicker": "Next up", "sub": "What it costs, and what changed"},
    "table": {"title": "Pixel 11 Pro vs Galaxy S27 Ultra", "columns": ["Spec", "Pixel 11 Pro", "Galaxy S27 Ultra"],
              "rows": [["Main sensor", "50 MP", "200 MP"], ["Zoom", "5x", "10x"], ["Video", "8K", "8K"],
                       ["Battery", "5,060 mAh", "5,000 mAh"], ["Price", "$999", "$1,199"]]},
}


def sample_for_kind(kind: str) -> dict:
    import copy
    return copy.deepcopy(SAMPLES[kind])


def sample_for_type(type_: str) -> dict:
    from . import catalog
    return sample_for_kind(catalog.TYPES[type_][0])
