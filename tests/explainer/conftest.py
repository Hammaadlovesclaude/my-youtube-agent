import json
import os

import pytest

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures", "explainer")


@pytest.fixture
def edl():
    """A complete, valid explainer EDL (the Nvidia test video, converted to the current schema)."""
    with open(os.path.join(FIXTURES, "edl_full.json")) as f:
        return json.load(f)


@pytest.fixture(autouse=True)
def _isolate_usage_ledger(tmp_path, monkeypatch):
    """Explainer tests book Gemini calls: never into the real data/longform_usage.json."""
    from agent.longform import usage
    monkeypatch.setattr(usage, "PATH", str(tmp_path / "usage.json"))
