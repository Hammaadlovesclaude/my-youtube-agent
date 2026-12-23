"""The explainer's share of the day's Gemini calls.

The normal pipeline spends the same free tier (85-171 ledger entries a day, cap 400 in
agent/longform/usage.py), so the explainer gets a small fixed budget and checks the rest of the
day's allowance before it starts. A ledger entry is one attempt on one model (llm.py books each
attempt), so a logical call that falls back to a second model costs two. Every attempt is booked
in gemini_text by llm.py and again here in explainer_gemini.
"""
import json
import os
from datetime import datetime, timezone

from .. import llm
from ..longform import usage

# Logical calls the writer plans to make. Photo checks are batched: up to 24 thumbnails a call.
PLAN = {"topic": 1, "write": 1, "factcheck": 1, "repair": 2, "recheck": 1, "vision": 4}
CAP = usage.CAPS["explainer_gemini"]          # ledger entries per day, retries included
MIN_NEEDED = 4                                # pick + write + fact-check + one photo check
RESERVE = int(os.getenv("EXPLAINER_GEMINI_RESERVE", "150"))   # kept for the normal long-form while it has not run
MORNING_HOLD = 8                              # one full attempt, kept for the Air's early-morning run
MORNING_UTC_HOUR = 20                         # from here on the early-morning run may spend what was held
LONGFORM_HISTORY = os.path.join(os.path.dirname(__file__), "..", "..", "content", "longform_history.json")


def normal_video_done(today: str = None) -> bool:
    """True once today's (UTC, like the ledger) normal long-form is up: it has used what it needed, so no reserve."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        with open(LONGFORM_HISTORY) as f:
            return any(h.get("date") == today and h.get("video_id") for h in json.load(f))
    except (OSError, ValueError, AttributeError):
        return False


def morning_hold(now: datetime = None) -> int:
    """Entries a run must leave untouched. The Air's early-morning IST run is late in the same UTC day; daytime runs
    that failed used to spend the whole share, so the morning run stopped before its first call (2026-12-21 and 22)."""
    now = now or datetime.now(timezone.utc)
    return 0 if now.hour >= MORNING_UTC_HOUR else MORNING_HOLD


class BudgetError(RuntimeError):
    """Not enough of today's Gemini allowance to run; the run should go red rather than start."""


class Budget:
    def __init__(self, cap: int = None):
        self.cap = max(0, min(cap or CAP, usage.remaining("explainer_gemini") - morning_hold()))
        self.spent = 0
        self.log: list[tuple[str, int]] = []

    def preflight(self) -> None:
        text_left = usage.remaining("gemini_text")
        if self.cap < MIN_NEEDED:
            raise BudgetError(f"explainer Gemini budget for today is used up "
                              f"({usage.used('explainer_gemini')}/{usage.CAPS['explainer_gemini']}"
                              f", {morning_hold()} kept for the morning run)")
        reserve = 0 if normal_video_done() else RESERVE
        if text_left < self.cap + reserve:
            raise BudgetError(f"only {text_left} Gemini calls are left today (cap {usage.CAPS['gemini_text']}); "
                              f"the explainer needs up to {self.cap} plus {reserve} kept for the normal videos")
        if not llm.available():
            raise BudgetError("no GEMINI_API_KEY or OPENROUTER_API_KEY is set")

    @property
    def left(self) -> int:
        return self.cap - self.spent

    def generate(self, label: str, prompt: str, **kw):
        """llm.generate, limited to what is left of this run's budget and booked in the ledger."""
        if self.left <= 0:
            raise BudgetError(f"explainer Gemini budget ({self.cap}) used up before {label!r}")
        meter = {"left": self.left}
        try:
            return llm.generate(prompt, meter=meter, **kw)
        finally:
            used = self.left - meter["left"]
            self.spent += used
            self.log.append((label, used))
            if used:
                try:
                    usage.take("explainer_gemini", used)
                except usage.CapReached:
                    pass

    def summary(self) -> str:
        return f"Gemini ledger entries: {self.spent}/{self.cap} (" + ", ".join(f"{k} {v}" for k, v in self.log) + ")"
