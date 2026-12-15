"""
Themes: complete looks. Each is data (palette, fonts, shape language, which
furniture and background the page builds); the CSS and JS that act on these
names live in web/themes.css and web/furniture.js.

A theme also carries ACCENT sets, so the same theme looks different on
different days, and a `shape` the transitions borrow for their masks.
Motion personalities (how things arrive) are separate from themes and combine
with any of them.
"""
import datetime as _dt
import os

PERSONALITIES = ["snappy", "cinematic", "mechanical", "typewriter", "glitch", "kinetic"]

_BASE = dict(
    bg="#0b0c0f", bg2="#101216", ink="#f4f5f2", mute="#8a9099", line="#262a31", panel="#14171c",
    a="#c8ff2e", b="#f4f5f2", c="#8a9099", pos="#8cf05a", neg="#ff5a4a",
    r="0px", bw="1px", fh="Inter", fb="Inter", fm="JetBrains Mono", fhw="900", fhs="100%", htt="none", hls="-0.03em",
    mtt="uppercase", mls="0.14em", shadow="none", fnw="900", nls="-0.04em", lh="1.02",
)


def _t(name, label, shape, furn, accents, **v):
    return {"name": name, "label": label, "shape": shape, "furn": furn,
            "vars": {**_BASE, **v}, "accents": accents}


def _ac(*pairs):
    out = []
    for p in pairs:
        if isinstance(p, dict):
            out.append(p)
            continue
        a, b = p[0], p[1]
        out.append({"a": a, "b": b, **({"c": p[2]} if len(p) > 2 else {})})
    return out


THEMES = {t["name"]: t for t in [
    _t("spec", "Spec (black and lime)", "bars", "spec",
       _ac(("#c8ff2e", "#f4f5f2"), ("#c8ff2e", "#38e1ff"), ("#ff8a1f", "#f4f5f2"), ("#38e1ff", "#c8ff2e"), ("#ff6b57", "#f4f5f2")),
       r="0px", bw="1px"),
    _t("blueprint", "Blueprint", "square", "blueprint",
       _ac(("#ffd23f", "#8fe3ff"), ("#ffa75e", "#ffffff"), ("#8dffc4", "#ffffff"), ("#ffffff", "#ffd23f"), ("#ffb0a0", "#8fe3ff")),
       bg="#0f4c81", bg2="#0b3d6b", ink="#eaf4ff", mute="#9ec7ec", line="rgba(190,225,255,.55)", panel="rgba(255,255,255,.06)",
       pos="#9dffb4", neg="#ffb0a0", fh="Barlow Condensed", fb="Barlow Condensed", fm="JetBrains Mono", fhw="700", htt="uppercase",
       hls="0.01em", bw="1.5px", fnw="700", nls="0"),
    _t("terminal", "Phosphor terminal", "square", "terminal",
       _ac(dict(a="#ffb000", b="#ffe08a", ink="#ffb000", mute="#b27800", line="#5a3c00", panel="#120c02", pos="#ffe08a"),
           dict(a="#39ff7a", b="#b6ffcf", ink="#39ff7a", mute="#25b858", line="#0f5a2a", panel="#04120a", pos="#b6ffcf", neg="#ffb000"),
           dict(a="#5cf0ff", b="#c8fbff", ink="#5cf0ff", mute="#2fa5b4", line="#0e4a54", panel="#03121a", pos="#c8fbff", neg="#ffb000"),
           dict(a="#f2f2e6", b="#ffffff", ink="#e6e6da", mute="#9a9a8e", line="#4a4a40", panel="#0e0e0c", pos="#ffffff", neg="#ff8a5a"),
           dict(a="#ff9a3c", b="#ffd9a8", ink="#ff9a3c", mute="#b86a1c", line="#5a3210", panel="#140a03", pos="#ffd9a8")),
       bg="#070503", bg2="#0d0904", neg="#ff6a3a",
       fh="VT323", fb="VT323", fm="VT323", fhw="400", htt="uppercase", hls="0.02em", mls="0.08em", bw="2px", fnw="400", nls="0"),
    _t("editorial", "Editorial white and red", "slash", "editorial",
       _ac(("#e10600", "#0b0b0b"), ("#0038ff", "#0b0b0b"), ("#00704a", "#0b0b0b"), ("#b8007a", "#0b0b0b"), ("#bd4a00", "#0b0b0b")),
       bg="#fafafa", bg2="#f0f0f0", ink="#0b0b0b", mute="#5c5c5c", line="#0b0b0b", panel="#ffffff", pos="#0b0b0b", neg="#e10600",
       fh="Archivo", fb="Archivo", fhw="900", fhs="68%", htt="uppercase", hls="-0.005em", bw="3px", fnw="900", nls="-0.01em"),
    _t("metal", "Brushed metal", "hex", "metal",
       _ac(("#e3ecf3", "#ff6a1a"), ("#e3ecf3", "#4de1d2"), ("#e3ecf3", "#ff5a4f"), ("#ffcf70", "#e3ecf3"), ("#9ad8ff", "#e3ecf3")),
       bg="#15181b", bg2="#1d2226", ink="#e9edf0", mute="#8b949c", line="#3c434a", panel="#1c2125", pos="#4de1d2", neg="#ff6a1a",
       fh="Orbitron", fb="Space Grotesk", fhw="800", htt="uppercase", hls="0.01em", r="3px", bw="1px", fnw="800", nls="0",
       shadow="inset 0 1px 0 rgba(255,255,255,.12), 0 6px 14px rgba(0,0,0,.45)"),
    _t("neon", "Neon duotone", "circle", "neon",
       _ac(("#ff2d8a", "#00f0d0"), ("#ff7a00", "#00e5c8"), ("#b6ff00", "#2de2ff"), ("#2de2ff", "#ffd23f"), ("#ff4d4d", "#00f0d0")),
       bg="#06070a", bg2="#0b0c11", ink="#f4f4f6", mute="#8b8e99", line="#262a32", panel="#0c0d11", pos="#00f0d0", neg="#ff2d8a",
       fh="Space Grotesk", fb="Space Grotesk", fhw="700", hls="-0.02em", r="4px", bw="1.5px", fnw="800", nls="-0.02em"),
    _t("swiss", "Swiss grid", "square", "swiss",
       _ac(("#c72a00", "#0c0c0c"), ("#0a3cff", "#0c0c0c"), ("#00794a", "#0c0c0c"), ("#b8007a", "#0c0c0c"), ("#0c0c0c", "#c72a00")),
       bg="#eceef0", bg2="#e3e6e9", ink="#0c0c0c", mute="#5a5e64", line="#0c0c0c", panel="#ffffff", pos="#00794a", neg="#c72a00",
       fh="Hanken Grotesk", fb="Hanken Grotesk", fhw="800", hls="-0.04em", bw="2px", fnw="800", nls="-0.04em"),
    _t("warm", "Ember", "circle", "warm",
       _ac(("#ff7a45", "#ffc2a3"), ("#ffb02e", "#ff7a45"), ("#ff6f8e", "#ffc2a3"), ("#7fe0a0", "#ffb02e"), ("#ff9a3c", "#ff6f8e")),
       bg="#1b0d0b", bg2="#241210", ink="#fff3ee", mute="#c49a8e", line="#4a2a24", panel="#2a1512", pos="#7fe0a0", neg="#ff6f6f",
       fh="Fraunces", fb="Inter", fhw="800", hls="-0.02em", r="14px", bw="1px", fnw="800", nls="-0.03em",
       shadow="0 10px 30px rgba(0,0,0,.4)"),
    _t("synth", "Retro 80s synth", "slash", "synth",
       _ac(("#ff4f9a", "#ffd23f"), ("#22e5ff", "#ff4f9a"), ("#ff8a1f", "#ff4f9a"), ("#ffd23f", "#22e5ff"), ("#b6ff3b", "#22e5ff")),
       bg="#050a1c", bg2="#0b1530", ink="#f2f8ff", mute="#8fa8d6", line="#1d3366", panel="#0a1228", pos="#ffd23f", neg="#ff4f9a",
       fh="Archivo", fb="Archivo", fhw="900", fhs="125%", htt="uppercase", hls="0.0em", bw="2px", fnw="900", nls="-0.02em"),
    _t("newsprint", "Newsprint", "square", "newsprint",
       _ac(("#c1121f", "#111111"), ("#1d3fbb", "#111111"), ("#07693f", "#111111"), ("#8a3b00", "#111111"), ("#111111", "#c1121f")),
       bg="#dedfe0", bg2="#d2d3d5", ink="#111111", mute="#4f5256", line="#111111", panel="#e9eaea", pos="#07693f", neg="#c1121f",
       fh="Playfair Display", fb="Inter", fhw="900", hls="-0.02em", bw="2px", fnw="900", nls="-0.03em"),
    _t("graphite", "Matte graphite", "circle", "graphite",
       _ac(("#7dffcf", "#e6f0f5"), ("#9ad8ff", "#e6f0f5"), ("#ffcf5a", "#e6f0f5"), ("#ff7f6b", "#e6f0f5"), ("#c8ff2e", "#9ad8ff")),
       bg="#101214", bg2="#15181b", ink="#eef1f3", mute="#8a9299", line="#2a3035", panel="#171b1e", pos="#7dffcf", neg="#ff7f6b",
       fh="Space Grotesk", fb="Space Grotesk", fhw="700", hls="-0.035em", r="10px", bw="1px", fnw="700", nls="-0.04em"),
    _t("pop", "Primary pop", "square", "pop",
       _ac(("#d91e1e", "#1f4bff", "#ffd400"), ("#1f4bff", "#d91e1e", "#ffd400"), ("#087a45", "#1f4bff", "#ffd400"),
           ("#c44a00", "#1f4bff", "#ffd400"), ("#1f4bff", "#087a45", "#ff9bd0")),
       bg="#ffffff", bg2="#f2f2f2", ink="#0d0d0d", mute="#4a4a4a", line="#0d0d0d", panel="#ffffff", pos="#1f4bff", neg="#d91e1e",
       fh="Bowlby One", fb="Archivo", fhw="400", hls="-0.01em", r="4px", bw="4px", fnw="400", nls="0", shadow="6px 6px 0 #0d0d0d"),
    _t("carbon", "Carbon fibre", "slash", "carbon",
       _ac(("#ff2a1a", "#ffd000"), ("#ff7a00", "#ffffff"), ("#00e676", "#ffffff"), ("#2ab4ff", "#ffd000"), ("#ffd000", "#ffffff")),
       bg="#0a0a0a", bg2="#111111", ink="#f2f2f2", mute="#8d8d8d", line="#2e2e2e", panel="#121212", pos="#00e676", neg="#ff2a1a",
       fh="Chakra Petch", fb="Chakra Petch", fhw="700", htt="uppercase", hls="0.01em", r="0px", bw="2px", fnw="700", nls="0"),
    _t("holo", "Holographic foil", "diamond", "holo",
       _ac(("#5ff2d0", "#ffd36b"), ("#7fd6ff", "#b8ff9a"), ("#ffd36b", "#5ff2d0"), ("#ff9f7a", "#7fe6ff"), ("#c8ff2e", "#7fd6ff")),
       bg="#08090c", bg2="#0e1014", ink="#f6f8f8", mute="#8e949a", line="#272c33", panel="#0f1115", pos="#5ff2d0", neg="#ff9f7a",
       fh="Unbounded", fb="Space Grotesk", fhw="700", hls="-0.03em", r="6px", bw="1px", fnw="700", nls="-0.04em"),
    _t("riso", "Risograph", "circle", "riso",
       _ac(("#c2186f", "#00709f", "#ffe800"), ("#b83c00", "#00756d", "#ffe800"), ("#00756d", "#c2186f", "#ffe800"),
           ("#00709f", "#b83c00", "#ff8fc4"), ("#007a3d", "#c2186f", "#ffe800")),
       bg="#f1f3f2", bg2="#e7eae9", ink="#14162b", mute="#53566e", line="#14162b", panel="#f8f9f8", pos="#00709f", neg="#c2186f",
       fh="Bricolage Grotesque", fb="Space Grotesk", fhw="800", fhs="100%", hls="-0.04em", bw="2px", fnw="800", nls="-0.05em"),
    _t("brutal", "Brutalist mono", "square", "brutal",
       _ac(("#d4001a", "#000000"), ("#0033ff", "#000000"), ("#007a38", "#000000"), ("#a84400", "#000000"), ("#000000", "#d4001a")),
       bg="#e9e9e9", bg2="#dcdcdc", ink="#000000", mute="#4d4d4d", line="#000000", panel="#ffffff", pos="#000000", neg="#d4001a",
       fh="JetBrains Mono", fb="JetBrains Mono", fm="JetBrains Mono", fhw="800", htt="uppercase", hls="-0.04em", bw="3px", fnw="800", nls="-0.06em"),
]}

THEME_ORDER = list(THEMES)
STRIDE = 7  # coprime to 16: consecutive days land on very different themes


def day_ordinal(date=None) -> int:
    return (date or _dt.date.today()).toordinal()


def pick_look(date=None, slot: int = 0) -> dict:
    """Today's look for one video: theme, accent set and motion personality.
    Consecutive days always differ in theme and in personality; a theme's accent
    set advances each time the theme comes round."""
    n = day_ordinal(date)
    forced = os.getenv("LONGFORM_THEME")
    idx = (n * STRIDE + slot * 5) % len(THEME_ORDER)
    name = forced if forced in THEMES else THEME_ORDER[idx]
    theme = THEMES[name]
    cycle = (n * STRIDE + slot * 5) // len(THEME_ORDER)
    accent = cycle % len(theme["accents"])
    pers = PERSONALITIES[(n * 5 + slot * 3 + 2 * (n // 6)) % len(PERSONALITIES)]
    return {"theme": name, "accent": accent, "personality": pers}
