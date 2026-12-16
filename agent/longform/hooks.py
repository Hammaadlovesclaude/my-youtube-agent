"""
Opening-line checks for long-form chapters and Shorts.

Ported from the history channel's hook engineering (agent/script_writer.py,
commit 170aebb1). Every chapter but the verdict can be cut into a Short, so its
first sentence is what a viewer swiping in hears first: it must make sense with
no earlier chapter, be short, and carry something concrete (the product or a
number). Today's 2026-12-16 video opened "Foldables are getting wider..." and
its Shorts "Let us talk about the footprint..." / "Of course, premium hardware...".

These problems are fed back to the model on a retry, but never cost an upload.
"""
import re

from . import match

MAX_WORDS = 14       # the prompt asks for 12; models overshoot by a word or two
# Throat-clearing and words that point back at something the viewer never saw.
BANNED_OPENERS = (
    "did you know", "here's", "here is", "imagine", "what if i told you", "let me", "let's", "let us",
    "in this video", "picture this", "hey", "hi ", "hello", "welcome", "so,", "so ", "now,", "now ",
    "of course", "but ", "and ", "also", "plus", "underneath", "beneath", "speaking of", "moving on", "next,",
    "another", "as for", "meanwhile", "on top of", "beyond", "finally", "that ", "this ", "these ", "those ",
    "it ", "it's", "they ", "then", "okay", "alright", "well,", "first,", "second,", "third,", "of note",
)


def first_sentence(text: str) -> str:
    return ((match.sentences(text or "") or [(0, "")])[0][1]).strip()


def _specific(sentence: str, product: str) -> bool:
    if re.search(r"\d", sentence):
        return True
    words = {w for w in re.findall(r"[a-z0-9]+", (product or "").lower()) if len(w) > 2}
    return bool(words & set(re.findall(r"[a-z0-9]+", sentence.lower())))


def problems(text: str, product: str = "") -> list[str]:
    """Why this narration's opening line is a weak hook; empty if it is fine."""
    first = first_sentence(text)
    if not first:
        return ["has no opening sentence"]
    out = []
    n = len(first.split())
    if n > MAX_WORDS:
        out.append(f"opens with a {n}-word sentence; the hook must be 12 words or fewer")
    low = first.lower().lstrip("\"'")
    bad = next((b for b in BANNED_OPENERS if low.startswith(b)), None)
    if bad:
        out.append(f"opens with {bad.strip()!r}; the first words must be the surprising fact itself, "
                   "with no greeting, connector or reference to an earlier chapter")
    if not _specific(first, product):
        out.append(f"opening line {first!r} names neither the product nor a number; lead with the concrete detail")
    return out


def chapter_problems(script: dict) -> list[str]:
    """Hook problems in every chapter that could become a Short (all but the last)."""
    chapters = script.get("chapters") if isinstance(script, dict) else None
    if not isinstance(chapters, list):
        return []
    product = str(script.get("product") or "")
    out = []
    for n, ch in enumerate(chapters[:-1]):
        if isinstance(ch, dict) and isinstance(ch.get("narration"), str):
            out += [f"chapter {n} {p}" for p in problems(ch["narration"], product)]
    return out


def good_hook(chapter: dict, product: str = "") -> bool:
    return isinstance(chapter, dict) and not problems(chapter.get("narration", ""), product)
