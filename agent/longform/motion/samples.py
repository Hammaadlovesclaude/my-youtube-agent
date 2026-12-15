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
