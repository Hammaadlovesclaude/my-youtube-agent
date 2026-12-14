"""
Is this picture of the product being talked about?

A product name is reduced to its model tokens: every word with a digit
("s26", "17", "t6", "m5") plus model qualifiers ("ultra", "pro", "max").
Text (an image's alt text, caption, file name or page title) matches only if
it contains all of them, so "Galaxy S24 Ultra" never stands in for
"Galaxy S26 Ultra" and "iPhone 17 Pro" never for "iPhone 17 Pro Max".
"""
import re

QUALIFIERS = {"ultra", "pro", "max", "mini", "plus", "air", "fold", "flip", "neo",
              "lite", "edge", "fe", "se", "studio", "xl", "slim"}


def _norm(text: str) -> str:
    text = re.sub(r"&#x27;|&#39;|['’]s\b", " ", text or "")
    text = re.sub(r"(\d)\.(\d)", r"\1p\2", text)  # "Qi2.2" is one token, not "qi2" + "2"
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def model_tokens(name: str) -> set[str]:
    words = _norm(name).split()
    return {w for w in words if re.search(r"\d", w)} | {w for w in words if w in QUALIFIERS}


def has_model(name: str) -> bool:
    """True when the name pins down one model (it has a model number)."""
    return any(re.search(r"\d", t) for t in model_tokens(name))


def _present(token: str, text: str) -> bool:
    if re.search(r"\d", token):
        return re.search(rf"(?<![0-9]){re.escape(token)}(?![0-9])", text) is not None
    return re.search(rf"(?<![a-z]){re.escape(token)}s?(?![a-z])", text) is not None


def matches(name: str, text: str, context: str = "") -> bool:
    """Does `text` describe exactly the model in `name`? The model number must
    be in `text` itself; the family/brand may also come from `context` (the
    headline of the article the picture sits in)."""
    tokens = model_tokens(name)
    if not has_model(name):
        return False
    hay = _norm(text)
    # File names glue words together ("S26Ultra"): also look in a spaced copy.
    hay = hay + " " + re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", hay)
    if not all(_present(t, hay) for t in tokens):
        return False
    # The family or brand must be there too: "iPhone 17" is not "Pixel 17",
    # a Samsung Qi2 charger is not any Qi2 charger.
    family = _family(name)
    where = hay + " " + _norm(context)
    return not family or any(re.search(rf"(?<![a-z]){re.escape(f)}", where) for f in family)


def _family(name: str) -> set[str]:
    words = _norm(name).split()
    first_num = next((i for i, w in enumerate(words) if re.search(r"\d", w)), None)
    out = set()
    if words and not re.search(r"\d", words[0]):
        out.add(words[0])
    if first_num:
        prev = [w for w in words[:first_num] if len(w) >= 2]
        if prev:
            out.add(prev[-1])
    return out


GENERIC = {"samsung", "galaxy", "apple", "google", "pixel", "sony", "nikon", "canon", "fujifilm",
           "the", "new", "with", "and", "phone", "smartphone", "camera", "series", "model"} | QUALIFIERS


def mentioned(name: str, narration: str) -> bool:
    """Is the product in `name` named in the narration? By its model number,
    or, when the narrator spells the number out ("Qi two point two"), by at
    least two of its distinctive words ("Charger", "Trio")."""
    hay = _norm(narration)
    nums = [t for t in model_tokens(name) if re.search(r"\d", t)]
    if nums and all(_present(t, hay) for t in nums):
        return True
    words = {w for w in _norm(name).split() if len(w) >= 4 and w not in GENERIC and not re.search(r"\d", w)}
    return len(words) >= 2 and sum(_present(w, hay) for w in words) >= 2


def phrase_index(phrase: str, narration: str) -> int:
    """Character offset of `phrase` in `narration` ignoring case, punctuation
    and spacing; -1 when it isn't there."""
    want = re.sub(r"[^a-z0-9]+", " ", (phrase or "").lower()).strip()
    if not want:
        return -1
    # Map each normalised character back to its offset in the original.
    norm_chars, offsets = [], []
    prev_space = True
    for i, ch in enumerate((narration or "").lower()):
        c = ch if ch.isalnum() and ch.isascii() else " "
        if c == " ":
            if prev_space:
                continue
            prev_space = True
        else:
            prev_space = False
        norm_chars.append(c)
        offsets.append(i)
    hay = "".join(norm_chars)
    at = hay.find(want)
    return offsets[at] if at >= 0 else -1


def sentences(text: str) -> list[tuple[int, str]]:
    """(character offset, sentence) pairs covering the text. A full stop only
    ends a sentence before a space, so "$3.99" and "Qi2.2" stay whole."""
    return [(m.start(), m.group(0)) for m in re.finditer(r"(?s).+?(?:[.!?]+[\"')\]]*(?=\s|$)|$)\s*", text or "")
            if m.group(0).strip()]
