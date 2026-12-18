"""Narration: Qwen3-TTS (voice "Aiden", in a subprocess so its memory is freed before rendering), with Kokoro as
the automatic fallback. One cached WAV per beat. A video never mixes the two voices."""
import hashlib
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 24000
VOICE = os.getenv("KOKORO_VOICE", "am_michael")
SPEED = float(os.getenv("KOKORO_SPEED", "1.05"))
KOKORO_DIR = Path(os.path.expanduser(os.getenv("KOKORO_DIR", "~/.cache/kokoro")))
KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}

# Spoken-only substitutions (never shown on screen). Checked against Kokoro's phonemizer:
# these are the strings it read wrongly (digits as "fifteen.three", "nineteen hundred ninety
# three", "G T X" acronyms, "U.S.", CUDA as "KYOO-duh").
SUBSTITUTIONS = [
    (r"\bGTX 580\b", "G T X five eighty"),
    (r"\bRIVA 128\b", "RIVA one twenty eight"),
    (r"\bGeForce 256\b", "GeForce two fifty six"),
    (r"\bCUDA\b", "Cooda"),
    (r"\bU\.S\.", "U S"),
    (r"\b2000s\b", "two thousands"),
    (r"\b(\d+)\.(\d+)\b", r"\1 point \2"),
    (r"\b19(\d\d)\b", r"nineteen \1"),
    (r"\b20(1\d|2\d)\b", r"twenty \1"),
]


MONEY_UNIT = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)\s?(trillion|billion|million|thousand)\b", re.I)


def speakable(text):
    text = MONEY_UNIT.sub(r"\1 \2 dollars", text)
    text = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", text)
    text = re.sub(r"(\d)\s?%", r"\1 percent", text)
    text = text.replace("&", " and ")
    for pat, rep in SUBSTITUTIONS:
        text = re.sub(pat, rep, text)
    return text


def cache_name(ci, bi, text):
    h = hashlib.sha1(f"{VOICE}|{SPEED}|{speakable(text)}".encode()).hexdigest()[:10]
    return f"{ci}_{bi}_{h}.wav"


_model = None


def _kokoro():
    global _model
    if _model is None:
        from kokoro_onnx import Kokoro
        KOKORO_DIR.mkdir(parents=True, exist_ok=True)
        for name, url in KOKORO_FILES.items():
            p = KOKORO_DIR / name
            if not p.exists():
                import requests
                print(f"[voice] downloading {name}")
                with requests.get(url, stream=True, timeout=300) as r:
                    r.raise_for_status()
                    with open(str(p) + ".part", "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                os.replace(str(p) + ".part", p)
        _model = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
    return _model


def trim_silence(x, sr=SAMPLE_RATE, thresh_db=-46.0, pad=0.04, fade=0.008):
    if len(x) == 0:
        return x
    win = max(1, int(sr * 0.01))
    n = len(x) // win
    if n == 0:
        return x
    rms = np.sqrt(np.mean(x[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    loud = np.nonzero(20 * np.log10(rms + 1e-12) > thresh_db)[0]
    if len(loud) == 0:
        return x
    a = max(0, int(loud[0] * win - pad * sr))
    b = min(len(x), int((loud[-1] + 1) * win + pad * sr))
    y = x[a:b].copy()
    f = min(int(sr * fade), len(y) // 2)
    if f:
        ramp = np.linspace(0, 1, f, dtype=np.float32)
        y[:f] *= ramp
        y[-f:] *= ramp[::-1]
    return y


def write_wav(path, x, sr=SAMPLE_RATE):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32767
    return x, sr


ENGINE = None   # "qwen" or "kokoro": the voice of the last synth_beats() call
# EXPLAINER_VOICE: "qwen" (cached files, else synthesise), "cached" (only files a runner already made; the Air's
# mode: never load the 1.7B model on 8 GB), "kokoro" (the small fallback voice, everywhere).

QWEN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
QWEN_SPEAKER = "Aiden"
QWEN_LANGUAGE = "English"
QWEN_INSTRUCT = ("Talk like a normal American guy casually explaining something interesting to a friend. "
                 "Natural, relaxed, conversational, not like an announcer.")
QWEN_TIMEOUT = 3 * 3600


def qwen_text(text):
    """Qwen reads digits and dates well; only symbols need help."""
    text = MONEY_UNIT.sub(r"\1 \2 dollars", text)
    text = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", text)
    text = re.sub(r"(\d)\s?%", r"\1 percent", text)
    return text.replace("&", " and ")


def qwen_cache_name(ci, bi, text):
    h = hashlib.sha1(f"{QWEN_MODEL}|{QWEN_SPEAKER}|{QWEN_INSTRUCT}|{qwen_text(text)}".encode()).hexdigest()[:10]
    return f"q_{ci}_{bi}_{h}.wav"


def level_match(x, target_db=-21.0, max_gain_db=6.0):
    """Gentle per-beat level match so a beat is never much louder or quieter than the next."""
    if len(x) == 0:
        return x
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-9)
    gain = 10 ** (np.clip(target_db - 20 * np.log10(rms), -max_gain_db, max_gain_db) / 20)
    return np.clip(x * gain, -0.98, 0.98).astype(np.float32)


def resample(x, sr_from, sr_to=SAMPLE_RATE):
    if sr_from == sr_to or len(x) == 0:
        return x
    n = int(round(len(x) * sr_to / sr_from))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _paths(chapters, voice_dir, namer):
    return [[voice_dir / namer(ci, bi, b["say"]) for bi, b in enumerate(ch["beats"])] for ci, ch in enumerate(chapters)]


def _synth_qwen(chapters, voice_dir):
    paths = _paths(chapters, voice_dir, qwen_cache_name)
    jobs = [{"path": str(paths[ci][bi]), "text": qwen_text(b["say"]), "chapter": ci}
            for ci, ch in enumerate(chapters) for bi, b in enumerate(ch["beats"]) if not paths[ci][bi].exists()]
    if jobs and os.getenv("EXPLAINER_VOICE") == "cached":
        raise RuntimeError(f"{len(jobs)} narration file(s) missing; not synthesising on this machine")
    if jobs:
        print(f"[voice] synthesising {len(jobs)} beat(s) with Qwen3-TTS {QWEN_SPEAKER}")
        jf = voice_dir / "qwen_jobs.json"
        jf.write_text(json.dumps({"model": QWEN_MODEL, "speaker": QWEN_SPEAKER, "language": QWEN_LANGUAGE,
                                  "instruct": QWEN_INSTRUCT, "items": jobs}))
        r = subprocess.run([os.getenv("QWEN_PYTHON", sys.executable), "-m", "agent.explainer.render.qwen_worker",
                            "--jobs", str(jf)], timeout=QWEN_TIMEOUT,
                           cwd=str(Path(__file__).resolve().parents[3]))
        if r.returncode:
            raise RuntimeError(f"Qwen worker exited with {r.returncode}")
    missing = [p for row in paths for p in row if not p.exists()]
    if missing:
        raise RuntimeError(f"Qwen left {len(missing)} beat(s) unvoiced")
    _drop_stale(voice_dir, paths, qwen=True)
    return paths


def _drop_stale(voice_dir, paths, qwen):
    keep = {p.name for row in paths for p in row}
    for old in voice_dir.glob("*.wav"):
        if old.name.startswith("q_") == qwen and old.name not in keep:
            old.unlink()


def synth_beats(chapters, voice_dir):
    """Per-chapter lists of wav paths, all in one voice (Qwen3-TTS, or Kokoro if Qwen fails). Sets ENGINE."""
    global ENGINE
    voice_dir = Path(voice_dir)
    voice_dir.mkdir(parents=True, exist_ok=True)
    if os.getenv("EXPLAINER_VOICE", "qwen") in ("qwen", "cached"):
        try:
            paths = _synth_qwen(chapters, voice_dir)
            ENGINE = "qwen"
            return paths
        except Exception as e:  # noqa: BLE001 - any Qwen trouble means the whole video uses Kokoro
            print(f"::warning::Qwen3-TTS failed ({type(e).__name__}: {str(e)[:200]}); narrating with Kokoro instead")
    paths = _synth_kokoro(chapters, voice_dir)
    ENGINE = "kokoro"
    return paths


def _synth_kokoro(chapters, voice_dir):
    """Kokoro narration, cached by text hash."""
    paths, todo = [], 0
    for ci, ch in enumerate(chapters):
        row = []
        for bi, b in enumerate(ch["beats"]):
            p = voice_dir / cache_name(ci, bi, b["say"])
            row.append(p)
            if not p.exists():
                todo += 1
        paths.append(row)
    if todo:
        print(f"[voice] synthesising {todo} beat(s) with Kokoro {VOICE} x{SPEED}")
        model = _kokoro()
        for ci, ch in enumerate(chapters):
            for bi, b in enumerate(ch["beats"]):
                p = paths[ci][bi]
                if p.exists():
                    continue
                samples, rate = model.create(speakable(b["say"]), voice=VOICE, speed=SPEED, lang="en-us")
                assert rate == SAMPLE_RATE
                write_wav(p, trim_silence(samples.astype(np.float32)))
        _drop_stale(voice_dir, paths, qwen=False)
    return paths
