"""Binaries the renderer shells out to. The Air has no Homebrew: its ffmpeg lives in ~/bin."""
import os

FFMPEG = os.getenv("FFMPEG_BIN", "ffmpeg")
FFPROBE = os.getenv("FFPROBE_BIN", "ffprobe")
