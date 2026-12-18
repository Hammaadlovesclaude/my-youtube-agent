"""Blender entry point (Blender's own Python; never imported by the pipeline):

  blender -b -P run.py -- <template> <outdir> [--params JSON] [--preview] [--frame N] [--frames N]

Writes outdir/f_0001.png ... --preview renders 960x540 at 16 samples, --frame N one frame only.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import templates  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]


def opt(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


templates.render(argv[0], argv[1], json.loads(opt("--params", "{}")), preview="--preview" in argv,
                 frame=int(opt("--frame")) if opt("--frame") else None,
                 frames=int(opt("--frames", templates.FRAMES)))
