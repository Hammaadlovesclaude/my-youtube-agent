"""Runs Blender on one template and encodes the frames to an mp4 (one Blender process at a time: 8 GB RAM)."""
import os
import shutil
import subprocess
import tempfile

from ..render.tools import FFMPEG
from .registry import FRAMES

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.py")
CANDIDATES = (
    "~/Applications/Blender.app/Contents/MacOS/Blender",
    "/Applications/Blender.app/Contents/MacOS/Blender",
    "/opt/homebrew/bin/blender",
    "/usr/bin/blender",
)


def blender_bin() -> str | None:
    env = os.getenv("BLENDER_BIN")
    if env:
        return env
    for c in CANDIDATES:
        c = os.path.expanduser(c)
        if os.path.exists(c):
            return c
    return shutil.which("blender")


def render_shot(template: str, params: dict, out_mp4: str, draft: bool = False, frames: int = FRAMES,
                timeout: int = 1800) -> str:
    """Renders `frames` frames (960x540 at 16 samples when draft) and encodes out_mp4. Skips an existing file."""
    import json
    if os.path.exists(out_mp4):
        return out_mp4
    exe = blender_bin()
    if not exe:
        raise RuntimeError("Blender not found (set BLENDER_BIN)")
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=f"{template}_", dir=os.path.dirname(os.path.abspath(out_mp4)))
    try:
        cmd = [exe, "-b", "-P", RUN, "--", template, tmp, "--params", json.dumps(params), "--frames", str(frames)]
        if draft:
            cmd.append("--preview")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        n = len([f for f in os.listdir(tmp) if f.endswith(".png")])
        if r.returncode or n < frames:
            raise RuntimeError(f"Blender made {n}/{frames} frames for {template}: {(r.stderr or r.stdout)[-400:]}")
        part = out_mp4 + ".part.mp4"
        subprocess.run([FFMPEG, "-y", "-v", "error", "-framerate", "30", "-i", os.path.join(tmp, "f_%04d.png"),
                        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", part], check=True)
        os.replace(part, out_mp4)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_mp4
