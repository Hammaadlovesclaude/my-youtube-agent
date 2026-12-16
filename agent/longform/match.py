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
    # When the text names the family itself, the model number has to sit right behind it: "iPhone 11 Pro Note 20",
    # "A20 Pro chip iPhone" and "iPhone 20th anniversary" are not the iPhone 20 Pro.
    digits = [t for t in tokens if t.isdigit()]
    here = [f for f in family if re.search(rf"(?<![a-z]){re.escape(f)}", hay)]
    if digits and here:
        near = re.sub(r"(?<=[a-z])(?=\d)", " ", _norm(text))        # "iphone17pro" -> "iphone 17pro"
        # ... or a size in front of it ("13-inch iPad Pro").
        if not all(any(re.search(rf"(?<![a-z]){re.escape(f)}s?\s+(?:[a-z]+\s+){{0,2}}{d}(?![0-9])(?!(?:th|st|nd|rd)(?![a-z]))"
                                 rf"|(?<![0-9]){d}\s+inch\s+(?:[a-z]+\s+){{0,2}}{re.escape(f)}", near) for f in here) for d in digits):
            return False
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


_UNITS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split(), 1)}
_TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def _spoken(text: str, family: set[str]) -> str:
    """The text with spelled-out model numbers as digits ("iPhone twenty Pro" -> "iphone 20 pro", "S twenty
    six" -> "s26"). The narration is written the way a narrator says it, so this is what a model name has to be
    found in. Only a number right after the model's family word (or a lone letter like the S in S26) counts, and
    years ("twenty twenty-seven") and number runs it cannot read are left alone, so "30 percent" or a launch
    year is never taken for a Galaxy S30 or an iPhone 20."""
    words = _norm(text).split()
    out, i = [], 0
    while i < len(words):
        if words[i] not in _UNITS and words[i] not in _TENS:
            out.append(words[i])
            i += 1
            continue
        j = i
        while j < len(words) and (words[j] in _UNITS or words[j] in _TENS):
            j += 1
        nums, k = [], i
        while k < j:
            if words[k] in _TENS and k + 1 < j and words[k + 1] in _UNITS and _UNITS[words[k + 1]] < 10:
                nums.append(_TENS[words[k]] + _UNITS[words[k + 1]])
                k += 2
            else:
                nums.append(_TENS.get(words[k]) or _UNITS[words[k]])
                k += 1
        prev = out[-1] if out else ""
        if len(nums) == 1 and (prev in family or (len(prev) == 1 and prev not in ("a", "i"))):
            if prev in family:
                out.append(str(nums[0]))
            else:
                out[-1] = prev + str(nums[0])
        else:
            out.extend(words[i:j])
        i = j
    return " ".join(out)


def mentioned(name: str, narration: str) -> bool:
    """Is the product in `name` named in the narration? By its model number
    (as digits or spelled out), or, when the narrator spells the number out
    some other way ("Qi two point two"), by at least two of its distinctive
    words ("Charger", "Trio")."""
    hay = _norm(narration)
    nums = [t for t in model_tokens(name) if re.search(r"\d", t)]
    if nums:
        family = _family(name)
        spoken = _spoken(narration, family)
        if all(_present(t, hay) or _present(t, spoken) for t in nums):
            return True
        # A sentence about the iPhone 20 Pro is not about the "Titanium iPhone 15 Pro", whatever words they share.
        own = {t for t in nums if t.isdigit()}
        if own and any(m not in own for f in family
                       for m in re.findall(rf"(?<![a-z]){re.escape(f)}\s+(?:[a-z]+\s+)?(\d+)(?![a-z0-9])", hay + " " + spoken)):
            return False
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


# Stock footage of "a phone" is somebody else's phone: a leak video must never show one.
_DEVICE_WORDS = (
    "phone", "smartphone", "cellphone", "handset", "mobile", "iphone", "ipad", "android",
    "tablet", "laptop", "macbook", "chromebook", "computer", "pc", "desktop", "monitor", "screen", "display",
    "device", "gadget", "smartwatch", "watch", "wearable", "earbud", "headphone", "airpod", "headset", "vr",
    "glasses", "camera", "dslr", "mirrorless", "console", "gaming", "tv", "television", "tech", "technology")
_DEVICE_RE = re.compile(rf"(?<![a-z])(?:{'|'.join(_DEVICE_WORDS)})s?(?![a-z])")


def is_device_query(query: str) -> bool:
    """Would a stock-footage search for this show consumer devices (phones, tablets, laptops, watches,
    screens, gadgets)? Factories, offices and people without devices are fine."""
    return _DEVICE_RE.search(_norm(query)) is not None


def rumored(script: dict) -> bool:
    """Is this a rumor/leak video: does any chapter carry a claim labelled rumor?"""
    chapters = script.get("chapters") if isinstance(script, dict) else None
    return any(isinstance(c, dict) and c.get("status") == "rumor"
               for ch in chapters if isinstance(ch, dict) and isinstance(ch.get("claims"), list)
               for c in ch["claims"]) if isinstance(chapters, list) else False


LEAK_WORDS = ("leak", "leaked", "leaks", "render", "renders", "rendering", "cad", "dummy", "dummies", "mockup",
              "mock", "prototype", "schematic", "concept", "case leak")
_LEAK_RE = re.compile(rf"(?<![a-z])(?:{'|'.join(LEAK_WORDS)})(?![a-z])")


def has_leak_words(text: str) -> bool:
    return _LEAK_RE.search(_norm(text)) is not None


def leak_shot(name: str, alt: str, url: str = "", context: str = "") -> bool:
    """A leak picture from an article about `name` whose own caption never repeats the model number
    ("Leaked iPhone render" under a "Galaxy S27 Ultra leak" headline), as long as it names no other model of
    the family and the picture is described as a leak, render, CAD or dummy."""
    if not has_model(name) or not matches(name, context) or not has_leak_words(alt + " " + url):
        return False
    own = {t for t in model_tokens(name) if re.search(r"\d", t)}
    for fam in _family(name):
        for other in re.findall(rf"(?<![a-z]){re.escape(fam)}\s+(?:[a-z]+\s+)?([a-z]?\d+[a-z]?)(?![a-z0-9])", _norm(alt)):
            if other not in own:
                return False
    return True


def same_model(a: str, b: str) -> bool:
    return has_model(a) and has_model(b) and model_tokens(a) == model_tokens(b)


def swap_device_stock(v: dict, product: str, rumor: bool, narration: str, previous: str = "") -> dict | None:
    """A stock visual whose search would show devices becomes a visual of the video's own product (a leak
    picture for a rumored one) when the chapter talks about it, or in a rumor video, where every chapter is
    about it. None when there is nothing honest to show: the visual is dropped."""
    if not has_model(product) or not (rumor or mentioned(product, narration) or mentioned(product, previous)):
        return None
    kind = "concept" if rumor else "product"
    out = {"kind": kind, "product": product, **({"prompt": product} if kind == "concept" else {})}
    if v.get("say"):
        out["say"] = v["say"]
    return out
