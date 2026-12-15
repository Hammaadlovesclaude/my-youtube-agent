"""Sample data per kind, used by the review renders and by the tests."""
SAMPLES = {
    "title": {"title": "The price nobody expected", "kicker": "Next up", "sub": "What it costs, and what changed"},
    "table": {"title": "Pixel 11 Pro vs Galaxy S27 Ultra", "columns": ["Spec", "Pixel 11 Pro", "Galaxy S27 Ultra"],
              "rows": [["Main sensor", "50 MP", "200 MP"], ["Zoom", "5x", "10x"], ["Video", "8K", "8K"],
                       ["Battery", "5,060 mAh", "5,000 mAh"], ["Price", "$999", "$1,199"]]},
    "stat": {"value": "36 hours", "label": "Battery life", "context": "up 12 hours on last year, on one charge of video playback"},
    "versus": {"title": "A20 Pro vs Snapdragon 9 Gen 6", "names": ["A20 Pro", "Snapdragon 9 Gen 6"],
               "items": [{"label": "Single-core", "a": "3,920", "b": "3,410"}, {"label": "Multi-core", "a": "10,250", "b": "11,480"},
                         {"label": "GPU", "a": "62", "b": "59", "unit": "fps"}]},
    "ranking": {"title": "Fastest charging phones", "unit": "W", "items": [{"name": "OnePlus 15", "value": "120"}, {"name": "Galaxy S27 Ultra", "value": "65"},
                {"name": "Pixel 11 Pro", "value": "45"}, {"name": "iPhone 18 Pro", "value": "35"}, {"name": "Nothing Phone 4", "value": "33"}]},
    "bars": {"title": "Battery life by model", "unit": "hours", "points": [{"label": "Pixel 10", "value": "24"}, {"label": "Pixel 11", "value": "28"},
             {"label": "S26 Ultra", "value": "31"}, {"label": "S27 Ultra", "value": "36"}, {"label": "iPhone 18", "value": "27"}]},
    "line": {"title": "Pixel sales by quarter", "unit": "million units", "points": [{"label": "Q1", "value": "6.2"}, {"label": "Q2", "value": "7.1"},
             {"label": "Q3", "value": "6.8"}, {"label": "Q4", "value": "9.4"}, {"label": "Q1 26", "value": "8.9"}]},
    "share": {"title": "Smartphone market share", "items": [{"label": "Samsung", "value": "22"}, {"label": "Apple", "value": "19"},
              {"label": "Xiaomi", "value": "14"}, {"label": "Google", "value": "4"}, {"label": "Others", "value": "41"}]},
    "gauge": {"title": "Screen brightness", "label": "Peak brightness", "value": "2,600", "max": "3,000", "unit": "nits"},
    "score": {"title": "Our verdict", "value": "8.6", "max": "10", "breakdown": [{"label": "Camera", "value": "9.2"}, {"label": "Battery", "value": "8.8"},
              {"label": "Display", "value": "9.0"}, {"label": "Value", "value": "7.4"}]},
    "sizes": {"title": "Screen sizes to scale", "unit": "mm", "items": [{"label": "S27 Ultra Plus", "w": 81.0, "h": 168.0}, {"label": "Pixel 11 Pro", "w": 76.6, "h": 162.8},
              {"label": "iPhone 18", "w": 71.5, "h": 147.6}]},
    "timeline": {"title": "Pixel 11 release path", "events": [{"when": "Aug 12", "what": "Invites go out"}, {"when": "Aug 20", "what": "Launch event"},
                 {"when": "Aug 28", "what": "Preorders open"}, {"when": "Sep 11", "what": "In stores"}]},
    "price": {"title": "Starting price", "label": "Pixel 11 Pro, 256 GB", "value": "$999", "old": "$1,099"},
    "tiers": {"title": "Storage tiers", "items": [{"label": "128 GB", "price": "$799"}, {"label": "256 GB", "price": "$899"}, {"label": "512 GB", "price": "$1,099"}]},
    "proscons": {"title": "Galaxy S27 Ultra", "pros": ["Brighter 2,600 nit screen", "Longest battery in class", "10x optical zoom"],
                 "cons": ["Still $1,199", "Heavy at 232 g", "Slow wired charging"]},
    "list": {"title": "What is new", "items": ["Titanium frame", "Faster 120 Hz display", "Larger vapor chamber", "Qi2 magnets built in"]},
    "numbers": {"title": "Launch by the numbers", "items": [{"value": "200 MP", "label": "main camera"}, {"value": "5,000 mAh", "label": "battery"},
                {"value": "2,600 nits", "label": "peak brightness"}, {"value": "$1,199", "label": "starting price"}]},
    "specs": {"product": "Galaxy S27 Ultra", "rows": [["Display", "6.9 in OLED"], ["Chip", "Snapdragon 9 Gen 6"], ["RAM", "16 GB"], ["Camera", "200 MP"], ["Battery", "5,000 mAh"], ["Weight", "232 g"]]},
    "matrix": {"title": "Feature check", "columns": ["Pixel 11", "S27 Ultra", "iPhone 18"],
               "rows": [["Wireless charging", True, True, True], ["Satellite SOS", True, False, True], ["Stylus", False, True, False], ["Face unlock", "3D", "2D", "3D"]]},
    "before_after": {"title": "Battery life", "before": {"label": "Last year", "value": "24 h"}, "after": {"label": "This year", "value": "36 h"}},
    "quote": {"text": "This is the biggest camera change Apple has made in five years.", "source": "Mark Gurman", "role": "Bloomberg"},
    "source": {"outlet": "Bloomberg", "headline": "Apple plans a thinner iPhone with a new under-display camera", "date": "Dec 14"},
    "countdown": {"label": "Pixel 11 goes on sale", "date": "2099-09-11", "date_text": "September 11, 2099", "days": 270},
    "meter": {"claim": "Samsung will drop the S Pen slot on the S27 Ultra", "status": "rumor", "source": "Ice Universe"},
    "regions": {"title": "Where it launches", "regions": [{"name": "United States", "status": "available"}, {"name": "Europe", "status": "available"},
                {"name": "India", "status": "soon"}, {"name": "Japan", "status": "soon"}, {"name": "China", "status": "no"}, {"name": "Brazil", "status": "soon"}]},
    "keyword": {"text": "Thinner", "sub": "7.9 mm, the slimmest iPhone ever"},
    "callouts": {"title": "Galaxy S27 Ultra", "callouts": [{"label": "Main camera", "value": "200 MP"}, {"label": "Display", "value": "6.9 in"}, {"label": "Battery", "value": "5,000 mAh"}]},
}


def sample_for_kind(kind: str) -> dict:
    import copy
    return copy.deepcopy(SAMPLES[kind])


def sample_for_type(type_: str) -> dict:
    from . import catalog
    return sample_for_kind(catalog.TYPES[type_][0])


_L = "An unreasonably long label that nobody should ever write in a script"


def edge_cases(kind: str) -> list[tuple[str, dict]]:
    """(name, raw data) pairs that stress a kind: the smallest data the normalizer accepts, a single item (the
    templates must degrade quietly), and maximum item counts with very long labels, big numbers and units."""
    pts = lambda n, v, lab=_L: [{"label": lab if i == 0 else f"P{i}", "value": v(i)} for i in range(n)]
    cases = {
        "title": [("min", {"title": "Hi"}), ("long", {"title": _L, "kicker": _L, "sub": _L})],
        "table": [("min", {"title": "T", "columns": ["A", "B"], "rows": [["x", "1"]]}),
                  ("max", {"title": _L, "columns": ["A", _L, "C", "D"], "rows": [[_L, "1 TB", "512 GB", "$1,299.99"]] * 7})],
        "stat": [("min", {"value": "7"}), ("big", {"value": "12,345,678,901 requests", "label": _L, "context": _L * 2}), ("money", {"value": "$1,199", "label": "Price"}),
                 ("neg", {"value": "-4.5%", "label": "Change", "context": "down on last year"})],
        "versus": [("min", {"names": ["A", "B"], "items": [{"label": "x", "a": "1", "b": "2"}]}),
                   ("max", {"title": _L, "names": [_L, _L], "items": [{"label": _L, "a": "0.003", "b": "98,765,432", "unit": "fps"}, {"label": "x", "a": "4", "b": "12"},
                                                                      {"label": "Price", "a": "$1,199", "b": "$999"}, {"label": "y", "a": "36 h", "b": "24 h"}, {"label": "z", "a": "5", "b": "5"}, {"label": "w", "a": "1", "b": "2"}]})],
        "ranking": [("min", {"unit": "W", "items": [{"name": "a", "value": "1"}, {"name": "b", "value": "2"}]}), ("one", {"items": [{"name": "a", "value": "1"}]}),
                    ("max", {"title": _L, "unit": "nits", "items": [{"name": _L, "value": "1,000,000"}] + [{"name": f"{_L} {i}", "value": str(100 - i * 7)} for i in range(9)]}),
                    ("neg", {"items": [{"name": "a", "value": "-5"}, {"name": "b", "value": "12"}, {"name": "c", "value": "0"}]}),
                    ("units", {"items": [{"name": "a", "value": "120 W"}, {"name": "b", "value": "$1,199"}, {"name": "c", "value": "36 h"}, {"name": "d", "value": "2,600 nits"}]})],
        "bars": [("min", {"points": pts(2, lambda i: str(i + 1), "a")}), ("one", {"points": pts(1, lambda i: "5", "a")}), ("max", {"title": _L, "unit": "hours", "points": pts(8, lambda i: str(36 - i * 3))}),
                 ("neg", {"unit": "%", "points": pts(4, lambda i: str([-5, 10, -12, 3][i]), "a")}), ("big", {"unit": "x", "points": pts(5, lambda i: str(10 ** (i + 2)), "a")}),
                 ("units", {"unit": "h", "points": pts(5, lambda i: ["36 h", "$1,199", "2,600 nits", "12.5%", "4,000 mAh"][i], "x")})],
        "line": [("min", {"points": pts(3, lambda i: str(i + 1), "a")}), ("max", {"title": _L, "unit": "million units", "points": pts(10, lambda i: str(1000 + i * 3), "Q1 2026")}),
                 ("neg", {"points": pts(5, lambda i: str([-5, 3, -2, 8, 1][i]), "a")}), ("flat", {"points": pts(4, lambda i: "7", "a")}),
                 ("units", {"unit": "USD", "points": pts(5, lambda i: ["$1.2B", "$3.4B", "$2.9B", "$5,000M", "$6.1B"][i], "x")})],
        "share": [("min", {"items": [{"label": "a", "value": "1"}, {"label": "b", "value": "1"}]}), ("one", {"items": [{"label": "a", "value": "100"}]}),
                  ("max", {"title": _L, "items": [{"label": f"{_L} {i}", "value": str(50 - i * 7)} for i in range(6)]}), ("units", {"items": [{"label": "a", "value": "22%"}, {"label": "b", "value": "19.5 %"}, {"label": "c", "value": "$14"}]}), ("tiny", {"items": [{"label": "a", "value": "99.5"}, {"label": "b", "value": "0.3"}, {"label": "c", "value": "0.2"}]})],
        "gauge": [("min", {"value": "5"}), ("big", {"title": _L, "label": _L, "value": "2,600", "max": "3,000", "unit": "nits"}), ("over", {"value": "120", "max": "100", "unit": "%"}),
                  ("huge", {"value": "98,765,432", "unit": "requests per second"}), ("small", {"value": "0.4", "max": "1", "unit": "ms"}), ("with unit", {"value": "2,600 nits", "max": "3,000 nits"}), ("pct", {"value": "87%", "max": "100%"})],
        "score": [("min", {"value": "7"}), ("max", {"title": _L, "value": "10", "max": "10", "breakdown": [{"label": _L, "value": "10"}] + [{"label": f"b{i}", "value": "0"} for i in range(4)]}),
                  ("odd", {"value": "87", "max": "100", "breakdown": [{"label": "a", "value": "92"}, {"label": "b", "value": "3"}]})],
        "sizes": [("min", {"unit": "mm", "items": [{"label": "a", "w": 70, "h": 150}, {"label": "b", "w": 71, "h": 151}]}),
                  ("max", {"title": _L, "unit": "mm", "items": [{"label": _L, "w": 1000.5, "h": 2000}, {"label": "b", "w": 3, "h": 4}, {"label": "c", "w": 80, "h": 160}, {"label": "d", "w": 500, "h": 20}]})],
        "timeline": [("min", {"events": [{"when": "Aug 1", "what": "a"}, {"when": "", "what": "b"}]}), ("one", {"events": [{"when": "Aug 1", "what": "a"}]}),
                     ("max", {"title": _L, "events": [{"when": "September 2026", "what": _L}] * 6})],
        "price": [("min", {"value": "$5"}), ("old", {"title": _L, "label": _L, "value": "$1,199.99", "old": "$99,999.00"}), ("up", {"value": "$1,299", "old": "$999"}), ("same", {"value": "$999", "old": "$999"}), ("eur", {"value": "1.299 EUR", "old": "1.499 EUR"})],
        "tiers": [("min", {"items": [{"label": "a", "price": "$1"}, {"label": "b", "price": "$2"}]}), ("max", {"title": _L, "items": [{"label": _L, "price": "$1,299.99", "note": _L}] * 4})],
        "proscons": [("min", {"pros": ["a"], "cons": ["b"]}), ("max", {"title": _L, "pros": [_L] * 5, "cons": [_L] * 5})],
        "list": [("min", {"items": ["a", "b"]}), ("one", {"items": ["a"]}), ("max", {"title": _L, "items": [_L] * 7})],
        "numbers": [("min", {"items": [{"value": "1", "label": "a"}, {"value": "2", "label": "b"}, {"value": "3", "label": "c"}]}),
                    ("max", {"title": _L, "items": [{"value": "123,456,789 MP", "label": _L}] * 6})],
        "specs": [("min", {"product": "P", "rows": [["a", "b"], ["c", "d"]]}), ("max", {"product": _L, "rows": [[_L, _L]] * 8})],
        "matrix": [("min", {"columns": ["A"], "rows": [["x", True], ["y", False]]}), ("max", {"title": _L, "columns": [_L] * 4, "rows": [[_L, True, False, "3D", _L]] * 7})],
        "before_after": [("min", {"before": {"value": "1"}, "after": {"value": "2"}}), ("big", {"title": _L, "before": {"label": _L, "value": "1,000,000 h"}, "after": {"label": _L, "value": "36"}}),
                         ("down", {"before": {"label": "a", "value": "$999"}, "after": {"label": "b", "value": "$499"}})],
        "quote": [("min", {"text": "Short quote."}), ("max", {"text": _L * 4, "source": _L, "role": _L})],
        "source": [("min", {"headline": "H"}), ("max", {"outlet": _L, "headline": _L * 3, "date": _L})],
        "countdown": [("min", {"label": "x", "date": "2099-01-01"}), ("max", {"label": _L, "date": "2099-12-31"})],
        "meter": [("min", {"claim": "c", "status": "rumor"}), ("max", {"claim": _L * 3, "status": "confirmed", "source": _L})],
        "regions": [("min", {"regions": [{"name": "US", "status": "available"}]}), ("max", {"title": _L, "regions": [{"name": f"{_L[:20]} {i}", "status": ["available", "soon", "no"][i % 3]} for i in range(14)]})],
        "keyword": [("min", {"text": "Hi"}), ("max", {"text": "Extraordinarily", "sub": _L})],
        "callouts": [("min", {"callouts": [{"label": "a", "value": "1"}]}), ("max", {"title": _L, "callouts": [{"label": _L, "value": "5,000 mAh plus more"}] * 5})],
    }
    return cases.get(kind, [])
