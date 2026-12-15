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
        a, b = p[0], p[1]
        out.append({"a": a, "b": b, **({"c": p[2]} if len(p) > 2 else {})})
    return out


THEMES = {t["name"]: t for t in [
    _t("spec", "Spec (black and lime)", "bars", "spec",
       _ac(("#c8ff2e", "#f4f5f2"), ("#c8ff2e", "#38e1ff"), ("#ff8a1f", "#f4f5f2")),
       r="0px", bw="1px"),
    _t("blueprint", "Blueprint", "square", "blueprint",
       _ac(("#ffd23f", "#8fe3ff"), ("#ff8a3d", "#ffffff"), ("#8dffc4", "#ffffff")),
       bg="#0f4c81", bg2="#0b3d6b", ink="#eaf4ff", mute="#9ec7ec", line="rgba(190,225,255,.55)", panel="rgba(255,255,255,.06)",
       pos="#9dffb4", neg="#ffb0a0", fh="Barlow Condensed", fb="Barlow Condensed", fm="JetBrains Mono", fhw="700", htt="uppercase",
       hls="0.01em", bw="1.5px", fnw="700", nls="0"),
    _t("terminal", "Amber terminal", "square", "terminal",
       _ac(("#ffb000", "#ffe08a"), ("#39ff7a", "#b6ffcf"), ("#ffff00", "#00ffff")),
       bg="#070503", bg2="#0d0904", ink="#ffb000", mute="#a36c00", line="#5a3c00", panel="#120c02", pos="#ffe08a", neg="#ff6a3a",
       fh="VT323", fb="VT323", fm="VT323", fhw="400", htt="uppercase", hls="0.02em", mls="0.08em", bw="2px", fnw="400", nls="0"),
    _t("editorial", "Editorial white and red", "slash", "editorial",
       _ac(("#e10600", "#0b0b0b"), ("#0038ff", "#0b0b0b"), ("#ffb400", "#0b0b0b")),
       bg="#fafafa", bg2="#f0f0f0", ink="#0b0b0b", mute="#6a6a6a", line="#0b0b0b", panel="#ffffff", pos="#0b0b0b", neg="#e10600",
       fh="Archivo", fb="Archivo", fhw="900", fhs="68%", htt="uppercase", hls="-0.005em", bw="3px", fnw="900", nls="-0.01em"),
    _t("metal", "Brushed metal", "hex", "metal",
       _ac(("#e3ecf3", "#ff6a1a"), ("#e3ecf3", "#4de1d2"), ("#e3ecf3", "#ff3b30")),
       bg="#15181b", bg2="#1d2226", ink="#e9edf0", mute="#8b949c", line="#3c434a", panel="#1c2125", pos="#4de1d2", neg="#ff6a1a",
       fh="Orbitron", fb="Space Grotesk", fhw="800", htt="uppercase", hls="0.01em", r="3px", bw="1px", fnw="800", nls="0",
       shadow="inset 0 1px 0 rgba(255,255,255,.12), 0 6px 14px rgba(0,0,0,.45)"),
    _t("neon", "Neon duotone", "circle", "neon",
       _ac(("#ff2d8a", "#00f0d0"), ("#ff7a00", "#00e5c8"), ("#b6ff00", "#ff2bd6")),
       bg="#06070a", bg2="#0b0c11", ink="#f4f1f6", mute="#8b8794", line="#2a2630", panel="#0d0c11", pos="#00f0d0", neg="#ff2d8a",
       fh="Syne", fb="Space Grotesk", fhw="800", hls="-0.02em", r="4px", bw="1.5px", fnw="800", nls="-0.02em"),
    _t("swiss", "Swiss grid", "square", "swiss",
       _ac(("#ff3b00", "#0c0c0c"), ("#0a3cff", "#0c0c0c"), ("#00a35c", "#0c0c0c")),
       bg="#eceef0", bg2="#e3e6e9", ink="#0c0c0c", mute="#686c72", line="#0c0c0c", panel="#ffffff", pos="#00a35c", neg="#ff3b00",
       fh="Inter", fb="Inter", fhw="800", hls="-0.045em", bw="2px", fnw="800", nls="-0.05em"),
    _t("warm", "Warm studio", "circle", "warm",
       _ac(("#e8893a", "#f5c77e"), ("#d9b45a", "#f3ebe0"), ("#9fcf8a", "#f3ebe0")),
       bg="#16120e", bg2="#1d1814", ink="#f3ebe0", mute="#9a8d7e", line="#3a3027", panel="#201a15", pos="#9fcf8a", neg="#e0705a",
       fh="Bricolage Grotesque", fb="Inter", fhw="800", fhs="85%", hls="-0.03em", r="14px", bw="1px", fnw="800",
       shadow="0 10px 30px rgba(0,0,0,.35)"),
    _t("synth", "Retro 80s synth", "slash", "synth",
       _ac(("#ff3ea5", "#ffd23f"), ("#28f0ff", "#ff3ea5"), ("#ff8a1f", "#ff3ea5")),
       bg="#0a0408", bg2="#12060e", ink="#fff3fb", mute="#c58aae", line="#5a1a48", panel="#170a14", pos="#ffd23f", neg="#ff3ea5",
       fh="Archivo", fb="Archivo", fhw="900", fhs="125%", htt="uppercase", hls="0.0em", bw="2px", fnw="900", nls="-0.02em"),
    _t("newsprint", "Newsprint", "square", "newsprint",
       _ac(("#c1121f", "#111111"), ("#1d3fbb", "#111111"), ("#0b7a4b", "#111111")),
       bg="#dedfe0", bg2="#d2d3d5", ink="#111111", mute="#55585c", line="#111111", panel="#e9eaea", pos="#0b7a4b", neg="#c1121f",
       fh="Playfair Display", fb="Inter", fhw="900", hls="-0.02em", bw="2px", fnw="900", nls="-0.03em"),
    _t("graphite", "Matte graphite", "circle", "graphite",
       _ac(("#7dffcf", "#e6f0f5"), ("#9ad8ff", "#e6f0f5"), ("#ffcf5a", "#e6f0f5"), ("#ff7f6b", "#e6f0f5")),
       bg="#101214", bg2="#15181b", ink="#eef1f3", mute="#8a9299", line="#2a3035", panel="#171b1e", pos="#7dffcf", neg="#ff7f6b",
       fh="Space Grotesk", fb="Space Grotesk", fhw="700", hls="-0.035em", r="10px", bw="1px", fnw="700", nls="-0.04em"),
    _t("pop", "Primary pop", "square", "pop",
       _ac(("#ff2b2b", "#1f4bff", "#ffd400"), ("#1f4bff", "#ffd400", "#ff2b2b"), ("#ffd400", "#ff2b2b", "#1f4bff")),
       bg="#ffffff", bg2="#f2f2f2", ink="#0d0d0d", mute="#4a4a4a", line="#0d0d0d", panel="#ffffff", pos="#1f4bff", neg="#ff2b2b",
       fh="Archivo", fb="Archivo", fhw="900", hls="-0.03em", r="4px", bw="4px", fnw="900", shadow="6px 6px 0 #0d0d0d"),
    _t("carbon", "Carbon fibre", "slash", "carbon",
       _ac(("#ff2a1a", "#ffd000"), ("#ff7a00", "#ffffff"), ("#00e676", "#ffffff")),
       bg="#0a0a0a", bg2="#111111", ink="#f2f2f2", mute="#8d8d8d", line="#2e2e2e", panel="#121212", pos="#00e676", neg="#ff2a1a",
       fh="Barlow Condensed", fb="Barlow Condensed", fhw="900", htt="uppercase", hls="0.01em", r="0px", bw="2px", fnw="900", nls="0"),
    _t("holo", "Holographic", "diamond", "holo",
       _ac(("#5ff2d0", "#ff6fd8"), ("#ffd36b", "#5ff2d0"), ("#c8ff2e", "#ff6fd8")),
       bg="#09090b", bg2="#0f0f13", ink="#f6f6f8", mute="#8e8e99", line="#2b2b33", panel="#101014", pos="#5ff2d0", neg="#ff6fd8",
       fh="Syne", fb="Space Grotesk", fhw="800", hls="-0.02em", r="6px", bw="1px", fnw="800"),
    _t("riso", "Risograph", "circle", "riso",
       _ac(("#ff48a8", "#0078bf", "#ffe800"), ("#ff6c2f", "#00a99d", "#ffe800"), ("#00b45a", "#ff48a8", "#ffe800")),
       bg="#f1f3f2", bg2="#e7eae9", ink="#14162b", mute="#53566e", line="#14162b", panel="#f8f9f8", pos="#0078bf", neg="#ff48a8",
       fh="Bricolage Grotesque", fb="Space Grotesk", fhw="800", fhs="100%", hls="-0.04em", bw="2px", fnw="800", nls="-0.05em"),
    _t("brutal", "Brutalist mono", "square", "brutal",
       _ac(("#ffe600", "#000000"), ("#00ff66", "#000000"), ("#ff3b30", "#000000")),
       bg="#e9e9e9", bg2="#dcdcdc", ink="#000000", mute="#4d4d4d", line="#000000", panel="#ffffff", pos="#000000", neg="#ff3b30",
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
