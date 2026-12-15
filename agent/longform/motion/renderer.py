"""
Headless-Chromium renderer for the HTML motion graphics.

One browser per process (chapters render in worker processes, each gets its
own) and one page per frame size. A graphic is mounted once, then each frame
is `seek(t)` + a screenshot, so output is a pure function of (spec, t).
Frames where nothing is moving are not re-captured, which is exact, not an
approximation: the page tells us when each tween starts and ends.
"""
import atexit
import base64
import io
import os
import threading

from PIL import Image

from . import themes

FPS = 30
JPEG_QUALITY = 93
AMBIENT_STEP = 3          # frames between re-captures of slow background drift
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
ENGINE_URL = "file://" + os.path.join(WEB, "engine.html")

_lock = threading.Lock()
_renderer = None
_failed = False


class MotionError(RuntimeError):
    pass


def enabled() -> bool:
    """Planning-time check: cheap, does not start a browser."""
    if os.getenv("LONGFORM_MOTION", "1").lower() in ("0", "false", "no", "off"):
        return False
    import importlib.util
    return importlib.util.find_spec("playwright") is not None


def get_renderer():
    """The process-wide renderer, or None when Chromium cannot be launched."""
    global _renderer, _failed
    with _lock:
        if _renderer is None and not _failed:
            if not enabled():
                _failed = True
            else:
                try:
                    _renderer = MotionRenderer()
                    atexit.register(_renderer.close)
                except Exception as e:  # noqa: BLE001 - any launch problem means "use the Pillow fallback"
                    print(f"::warning::Motion graphics disabled, drawing the basic Pillow graphics instead: {e}")
                    _failed = True
        return _renderer


def available() -> bool:
    return get_renderer() is not None


def on_color(hex_color: str) -> str:
    """Text colour for a surface filled with `hex_color`: whichever of near-black and white contrasts more (WCAG)."""
    h = hex_color.lstrip("#")

    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    dark = (lum + 0.05) / (0.004 + 0.05)          # contrast against #0d0d0d
    light = 1.05 / (lum + 0.05)                   # contrast against white
    return "#0d0d0d" if dark >= light else "#ffffff"


def build_spec(type_: str, variant: int, data: dict, size, look: dict, duration: float, seed: int = 1) -> dict:
    theme = themes.THEMES[look["theme"]]
    acc = dict(theme["accents"][look.get("accent", 0) % len(theme["accents"])])
    acc["ona"] = on_color(acc["a"])
    return {"type": type_, "variant": variant, "data": data, "w": int(size[0]), "h": int(size[1]),
            "theme": {k: theme[k] for k in ("name", "furn", "vars")}, "accent": acc,
            "pers": look.get("personality", "snappy"), "seed": seed, "duration": duration}


class MotionRenderer:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            # --disable-frame-rate-limit: a screenshot otherwise waits for the next 60 Hz (often 30 Hz) compositor
            # tick; without the wait a capture takes half as long and the pixels are the same.
            self._browser = self._pw.chromium.launch(args=["--disable-lcd-text", "--font-render-hinting=none",
                                                           "--disable-gpu-vsync", "--disable-frame-rate-limit",
                                                           "--allow-file-access-from-files"])
        except Exception:
            self._pw.stop()
            raise
        self._pages: dict[tuple, tuple] = {}

    def close(self):
        try:
            self._browser.close()
            self._pw.stop()
        except Exception:  # noqa: BLE001
            pass

    def _page(self, size):
        key = tuple(size)
        if key not in self._pages:
            page = self._browser.new_page(viewport={"width": key[0], "height": key[1]}, device_scale_factor=1)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(ENGINE_URL)
            page.wait_for_function("typeof mount === 'function'")
            cdp = page.context.new_cdp_session(page)
            self._pages[key] = (page, cdp, errors)
        return self._pages[key]

    def mount(self, spec: dict):
        page, cdp, errors = self._page((spec["w"], spec["h"]))
        del errors[:]
        try:
            info = page.evaluate("s => mount(s)", spec)
        except Exception as e:  # noqa: BLE001
            raise MotionError(f"{spec['type']}/{spec['variant']}: {e}") from e
        if errors or info.get("errors"):
            raise MotionError(f"{spec['type']}/{spec['variant']} page errors: {(errors + info.get('errors', []))[:3]}")
        return page, cdp, info

    def shoot(self, page, cdp, t: float) -> Image.Image:
        page.evaluate("t => seek(t)", t)
        raw = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": JPEG_QUALITY, "optimizeForSpeed": True})["data"]
        return Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")

    def frames(self, spec: dict, n_frames: int, fps: int = FPS, start: int = 0):
        """Frames start..n_frames-1 (t = i/fps) as PIL images. Static stretches are repeated, not re-captured."""
        page, cdp, info = self.mount(spec)
        events, ambient = info["events"], info["ambient"]
        last, last_i = None, -10 ** 9
        for i in range(start, n_frames):
            t = i / fps
            if last is not None:
                moving = any(t0 < t + 1e-9 and t1 > (i - 1) / fps - 1e-9 for t0, t1 in events)
                if not moving and (not ambient or i - last_i < AMBIENT_STEP):
                    yield last
                    continue
            last, last_i = self.shoot(page, cdp, t), i
            yield last

    def still(self, spec: dict, t: float = None) -> Image.Image:
        page, cdp, info = self.mount(spec)
        return self.shoot(page, cdp, info["settle"] + .05 if t is None else t)

    def audit(self, spec: dict) -> dict:
        page, cdp, info = self.mount(spec)
        res = page.evaluate("() => audit()")
        res["errors"] = (res.get("errors") or []) + self._pages[(spec["w"], spec["h"])][2]
        return res


def graphic_frames(type_, variant, data, duration, size, look, seed=1, fps=FPS, extra=0.0):
    """Frames for one graphic shot (duration + an optional tail used by transitions)."""
    r = get_renderer()
    if r is None:
        raise MotionError("Chromium is not available")
    spec = build_spec(type_, variant, data, size, look, duration, seed)
    return r.frames(spec, int(round((duration + extra) * fps)), fps)
