"""
Seeded choices for one video: which graphic type/variant draws each visual and
which transition joins each pair of shots. Everything comes from one RNG, so a
run is reproducible, and from shuffled "bags", so choices are spread across
the video and never repeat back to back.
"""
import random

from . import catalog, themes, transitions

FPS = 30
# seconds each style needs to read well
DURATIONS = {
    "push": .45, "slide_over": .5, "reveal_under": .55, "zoom_through": .65, "zoom_cross": .5, "shutter": .5,
    "split": .5, "mask_reveal": .6, "block_wipe": .6, "pixelate": .5, "glitch": .4, "whip_blur": .4,
    "ink_sweep": .55, "dip_flash": .35, "radial_wipe": .55, "bars_stagger": .6, "rgb_split": .45, "ripple": .55,
    "scan_line": .5, "dissolve": .55, "stripe_wipe": .55, "card_lift": .75,
    "luma_wipe": .6, "venetian": .6, "page_slide": .65, "zoom_blur_punch": .4, "light_leak": .7, "iris_close": .6,
}
# how long a personality lets a transition run, relative to the table above
PACE = {"snappy": .95, "cinematic": 1.2, "mechanical": 1.0, "typewriter": 1.0, "glitch": .9, "kinetic": .9}
# transitions that suit a personality come round three times per shuffle instead of once
FAVOURS = {
    "snappy": {"push", "slide_over", "page_slide", "whip_blur", "zoom_blur_punch"},
    "cinematic": {"dissolve", "zoom_through", "zoom_cross", "light_leak", "iris_close"},
    "mechanical": {"block_wipe", "shutter", "bars_stagger", "venetian", "scan_line"},
    "typewriter": {"scan_line", "shutter", "reveal_under", "stripe_wipe", "split"},
    "glitch": {"glitch", "rgb_split", "pixelate", "dip_flash", "ripple"},
    "kinetic": {"whip_blur", "zoom_blur_punch", "ink_sweep", "mask_reveal", "push", "luma_wipe"},
}
FAVOUR_COPIES = 3
ONLY_MEDIA_TO_GRAPHIC = {"card_lift"}


class Bag:
    """Items come out in shuffled rounds; the first of a new round never equals the last of the old one."""

    def __init__(self, items, rnd: random.Random):
        self.items, self.rnd, self.queue, self.last = list(items), rnd, [], None

    def next(self, ok=lambda x: True):
        for _ in range(3):
            if not self.queue:
                self.queue = self.items[:]
                self.rnd.shuffle(self.queue)
                if self.queue and self.queue[-1] == self.last and len(self.queue) > 1:
                    self.queue[0], self.queue[-1] = self.queue[-1], self.queue[0]
            for i in range(len(self.queue) - 1, -1, -1):
                if self.queue[i] != self.last and ok(self.queue[i]):
                    self.last = self.queue.pop(i)
                    return self.last
            self.queue = []
        self.last = next(x for x in self.items if x != self.last and ok(x))
        return self.last


class Sequencer:
    def __init__(self, seed: int, look: dict):
        self.rnd = random.Random(seed)
        self.look = look
        self.bags: dict[str, Bag] = {}
        pers = look.get("personality")
        fav = FAVOURS.get(pers, set())
        self.pace = PACE.get(pers, 1.0)
        self.trans = Bag([n for n in transitions.NAMES for _ in range(FAVOUR_COPIES if n in fav else 1)], self.rnd)
        self.last_type = None
        self.last_dir: dict[str, int] = {}

    def graphic(self, kind: str) -> tuple[str, int]:
        """(type, variant) for a visual of this kind: all pairs of the kind rotate through a bag;
        also never the same type twice in a row when the kind has other types."""
        pairs = [(t, v) for t in catalog.types_for(kind) for v in range(catalog.variants(t))]
        if not pairs:
            return "title_kinetic", 0
        bag = self.bags.setdefault(kind, Bag(pairs, self.rnd))
        pick = bag.next(lambda p: p[0] != self.last_type or len({q[0] for q in pairs}) == 1)
        self.last_type = pick[0]
        return pick

    def transition(self, outgoing_is_media: bool, incoming_is_media: bool) -> dict:
        style = self.trans.next(lambda s: s not in ONLY_MEDIA_TO_GRAPHIC or (outgoing_is_media and not incoming_is_media))
        d = (self.last_dir.get(style, -1) + 1 + self.rnd.randrange(3)) % 4
        self.last_dir[style] = d
        return {"style": style, "dir": d, "seed": self.rnd.randrange(1 << 16),
                "frames": max(4, int(round(DURATIONS[style] * self.pace * FPS)))}


def accent_rgb(look: dict) -> tuple:
    th = themes.THEMES[look["theme"]]
    acc = th["accents"][look.get("accent", 0) % len(th["accents"])]
    h = acc["a"].lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def transition_ctx(look: dict, tr: dict) -> dict:
    return {"accent": accent_rgb(look), "ink": (240, 240, 240), "shape": themes.THEMES[look["theme"]]["shape"],
            "dir": tr["dir"], "seed": tr["seed"]}


def decorate(chapters: list[list[dict]], look: dict, seed: int, graphic_kinds=None) -> None:
    """Annotates every shot, in video order, with its graphic type/variant and with the
    transition INTO it. A shot that is followed by a transition gets `extra` frames:
    it keeps playing underneath the next shot's first frames."""
    seq = Sequencer(seed, look)
    prev = None
    for shots in chapters:
        for shot in shots:
            media = shot["kind"] == "media"
            if not media and shot["kind"] in (graphic_kinds or catalog.KINDS):
                shot["gtype"], shot["gvariant"] = seq.graphic(shot["kind"])
            if prev is not None:
                tr = seq.transition(prev["kind"] == "media", media)
                shot["transition"] = tr
                prev["extra"] = tr["frames"]
            prev = shot
