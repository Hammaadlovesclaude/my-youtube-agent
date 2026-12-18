"""Voice track assembly, music bed and two-pass loudness normalisation."""
import json
import re
import subprocess
from pathlib import Path

import numpy as np

from . import voice as V
from .tools import FFMPEG

MUSIC_DIR = Path(__file__).resolve().parents[3] / "assets" / "music" / "tech"
MUSIC_TRACK = "Ouroboros.mp3"
MUSIC_REL_DB = -23.0       # music sits ~0.07x (-23 dB) under the voice
SR = 48000


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def build_voice_track(plan, wav_paths):
    """float32 mono @ 24 kHz, exactly total_frames/fps long, beats on frame boundaries"""
    fps = plan["fps"]
    n = int(round(plan["total_frames"] * V.SAMPLE_RATE / fps))
    out = np.zeros(n, dtype=np.float32)
    for b in plan["beats"]:
        x, sr = V.read_wav(wav_paths[b["chapter"]][b["beat"]])
        a = int(round(b["audio_start_frame"] * V.SAMPLE_RATE / fps))
        seg = x[: max(0, n - a)]
        out[a:a + len(seg)] += seg
    return out


def decode(path, sr=SR, channels=2):
    r = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", str(channels),
                        "-ar", str(sr), "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, channels)


def loop_music(x, n, xfade=4.0):
    """loop x (N,2) to n samples with equal-power crossfades"""
    L = int(xfade * SR)
    if len(x) >= n:
        return x[:n].copy()
    t = np.linspace(0, np.pi / 2, L, dtype=np.float32)[:, None]
    fin, fout = np.sin(t), np.cos(t)
    out = x.copy()
    while len(out) < n:
        out[-L:] = out[-L:] * fout + x[:L] * fin
        out = np.concatenate([out, x[L:]])
    return out[:n]


def measure(path):
    """integrated LUFS and true peak dBTP of an audio/video file"""
    r = subprocess.run([FFMPEG, "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    s = r.stderr.split("Summary:")[-1]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", s).group(1))
    tp = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", s).group(1))
    return i, tp


def write_f32_wav(path, x, sr=SR):
    import soundfile as sf
    sf.write(str(path), x, sr, subtype="FLOAT")


def build_mix(plan, wav_paths, work_dir):
    """writes work/mix_pre.wav (48k stereo float). Returns its path."""
    work_dir = Path(work_dir)
    fps = plan["fps"]
    dur = plan["total_frames"] / fps
    vt = build_voice_track(plan, wav_paths)
    vpath = work_dir / "voice_track.wav"
    V.write_wav(vpath, vt)
    v48 = decode(vpath, SR, 1)[:, 0]
    n = int(round(dur * SR))
    v48 = np.pad(v48, (0, max(0, n - len(v48))))[:n]
    voice_lufs, _ = measure(vpath)
    mpath = MUSIC_DIR / MUSIC_TRACK
    music = loop_music(decode(mpath), n)
    wm = work_dir / "music_loop.wav"
    write_f32_wav(wm, music)
    music_lufs, _ = measure(wm)
    gain = 10 ** ((voice_lufs + MUSIC_REL_DB - music_lufs) / 20)
    music = music * gain
    # fade in 1.5 s, fade out the last 3 s
    fi, fo = int(1.5 * SR), int(3.0 * SR)
    music[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None]
    music[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None]
    mix = music + v48[:, None]
    path = work_dir / "mix_pre.wav"
    write_f32_wav(path, mix)
    return path, {"voice_lufs": voice_lufs, "music_lufs_before": music_lufs, "music_gain": gain,
                  "music": MUSIC_TRACK}


def loudnorm_filter(src, target=-14.0, tp=-2.0, lra=11.0):
    """two-pass: measure, then return a linear loudnorm filter string"""
    r = subprocess.run([FFMPEG, "-nostats", "-i", str(src), "-af",
                        f"loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    j = json.loads(re.findall(r"\{[^{}]*\}", r.stderr)[-1])
    return (f"loudnorm=I={target}:TP={tp}:LRA={lra}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
            f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
