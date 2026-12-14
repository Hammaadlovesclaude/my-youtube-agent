"""
Narration for long-form videos. No API quota is used by default.

  1. Kokoro (open-source, Apache-2.0, runs on the runner's CPU, unlimited).
     About 5x faster than real time on a 4-core runner: a 10-minute video
     takes ~2 minutes to voice.
  2. edge-tts with Microsoft's newer conversational voice, if Kokoro fails.
  3. Gemini TTS only when LONGFORM_TTS=gemini and CAP_GEMINI_TTS > 0: its
     free tier allows about 10 requests a day, too few to rely on.

A video never mixes voices: when an engine fails partway, every chapter is
re-spoken by the next one.
"""
import asyncio
import base64
import os
import re
import subprocess
import time
import wave

import requests

from . import usage

SAMPLE_RATE = 24000
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "am_michael")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.05"))
KOKORO_DIR = os.path.expanduser(os.getenv("KOKORO_DIR", "~/.cache/kokoro"))
KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
EDGE_VOICE = os.getenv("EDGE_TTS_VOICE", "en-US-AndrewMultilingualNeural")
EDGE_RATE = os.getenv("EDGE_TTS_RATE", "+6%")
GEMINI_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
GEMINI_VOICE = os.getenv("GEMINI_TTS_VOICE", "Puck")
GEMINI_STYLE = ("Read this like an enthusiastic, confident tech YouTuber talking to a friend: "
                "upbeat, natural pacing, slight excitement on big reveals")


class VoiceError(RuntimeError):
    pass


def duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def _write_wav(pcm: bytes, path: str, rate: int) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


# ----------------------------------------------------------------- kokoro ---

_kokoro = None


def _kokoro_model():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        os.makedirs(KOKORO_DIR, exist_ok=True)
        for name, url in KOKORO_FILES.items():
            path = os.path.join(KOKORO_DIR, name)
            if not os.path.exists(path):
                print(f"[voice] downloading {name}")
                with requests.get(url, stream=True, timeout=300) as r:
                    r.raise_for_status()
                    with open(path + ".part", "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                os.replace(path + ".part", path)
        _kokoro = Kokoro(os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx"),
                         os.path.join(KOKORO_DIR, "voices-v1.0.bin"))
    return _kokoro


def _speakable(text: str) -> str:
    """Kokoro reads symbols literally; expand the ones tech scripts use."""
    text = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", text)
    text = re.sub(r"(\d)\s?%", r"\1 percent", text)
    text = re.sub(r"(\d)\s?mm\b", r"\1 millimeters", text)
    text = re.sub(r"(\d)\s?GB\b", r"\1 gigabytes", text)
    text = re.sub(r"(\d)\s?TB\b", r"\1 terabytes", text)
    text = re.sub(r"(\d)\s?W\b", r"\1 watts", text)
    text = re.sub(r"(\d)\s?Hz\b", r"\1 hertz", text)
    return text.replace("&", " and ")


SENTENCE_GAP = 0.06


def sentences(text: str) -> list[tuple[int, str]]:
    """(character offset, sentence) pairs covering the text."""
    # A full stop only ends a sentence before a space: "$3.99" and "Qi2.2" stay whole.
    return [(m.start(), m.group(0)) for m in re.finditer(r"(?s).+?(?:[.!?]+[\"')\]]*(?=\s|$)|$)\s*", text)
            if m.group(0).strip()]


def _kokoro_tts(text: str, out_path: str) -> list[list[float]]:
    """Voices one sentence at a time so the start of every sentence is known
    exactly; returns [[char offset, seconds], ...] for shot and caption timing."""
    import numpy as np
    model = _kokoro_model()
    parts, marks, t, rate = [], [], 0.0, SAMPLE_RATE
    for start, sentence in sentences(text):
        samples, rate = model.create(_speakable(sentence), voice=KOKORO_VOICE, speed=KOKORO_SPEED,
                                     lang="en-us")
        marks.append([start, t])
        gap = np.zeros(int(rate * SENTENCE_GAP), dtype=samples.dtype)
        parts += [samples, gap]
        t += (len(samples) + len(gap)) / rate
    audio = np.concatenate(parts) if parts else np.zeros(rate // 2, dtype="float32")
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    _write_wav(pcm, out_path, rate)
    return marks


# -------------------------------------------------------------- edge-tts ---

async def _edge(text: str, mp3_path: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, EDGE_VOICE, rate=EDGE_RATE).save(mp3_path)


def _edge_tts(text: str, out_path: str) -> None:
    mp3 = out_path + ".mp3"
    for attempt in range(3):
        try:
            asyncio.run(_edge(text, mp3))
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                raise VoiceError(f"edge-tts failed: {type(e).__name__}: {e}") from e
            time.sleep(4 * (attempt + 1))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-ar", str(SAMPLE_RATE),
                    "-ac", "1", out_path], check=True)
    os.remove(mp3)


# ---------------------------------------------------------------- gemini ---

def _gemini_tts(text: str, out_path: str) -> None:
    usage.take("gemini_tts")
    body = {
        "contents": [{"parts": [{"text": f"{GEMINI_STYLE}:\n\n{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}}},
        },
    }
    r = requests.post(GEMINI_TTS_URL.format(model=GEMINI_TTS_MODEL),
                      params={"key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=300)
    if r.status_code != 200:
        raise VoiceError(f"Gemini TTS HTTP {r.status_code}: {r.text[:200]}")
    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    m = re.search(r"rate=(\d+)", part.get("mimeType", ""))
    _write_wav(base64.b64decode(part["data"]), out_path, int(m.group(1)) if m else SAMPLE_RATE)
    time.sleep(21)  # free tier: 3 requests a minute


# ------------------------------------------------------------------ main ---

def _normalize(path: str) -> None:
    """Trim edge silence, loudness-normalise to YouTube's -14 LUFS, and leave
    a short breath at the end so chapters don't run into each other."""
    tmp = path + ".norm.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", path, "-af",
        "silenceremove=start_periods=1:start_threshold=-50dB,"
        "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,apad=pad_dur=0.35",
        "-ar", str(SAMPLE_RATE), "-ac", "1", tmp], check=True)
    os.replace(tmp, path)


def _engines() -> list[tuple[str, callable, str]]:
    engines = []
    if (os.getenv("LONGFORM_TTS") == "gemini" and os.getenv("GEMINI_API_KEY")
            and usage.CAPS.get("gemini_tts", 0) > 0):
        engines.append(("gemini", _gemini_tts, GEMINI_VOICE))
    engines.append(("kokoro", _kokoro_tts, KOKORO_VOICE))
    engines.append(("edge-tts", _edge_tts, EDGE_VOICE))
    return engines


def narrate(chapters: list[dict], workdir: str) -> dict:
    """Writes chapter_{n}.wav for every chapter and sets ch['audio_path'] and
    ch['duration']. Returns {"engine": ..., "voice": ...}."""
    paths = [os.path.join(workdir, f"chapter_{n}.wav") for n in range(len(chapters))]
    errors = []
    for name, fn, voice_name in _engines():
        try:
            marks = [fn(ch["narration"], path) for ch, path in zip(chapters, paths)]
        except Exception as e:  # noqa: BLE001 - try the next engine for ALL chapters
            errors.append(f"{name}: {type(e).__name__}: {e}")
            print(f"[voice] {name} failed, re-voicing everything with the next engine: {e}")
            continue
        for ch, path, m in zip(chapters, paths, marks):
            raw = duration(path)
            _normalize(path)
            ch["audio_path"] = path
            ch["duration"] = duration(path)
            if m:
                # Normalising trims edge silence and pads 0.35 s: rescale.
                k = max(ch["duration"] - 0.35, 0.1) / max(raw, 0.1)
                ch["marks"] = [[c, round(t * k, 3)] for c, t in m]
            else:
                ch.pop("marks", None)
        return {"engine": name, "voice": voice_name}
    raise VoiceError("Every voice engine failed:\n  " + "\n  ".join(errors))
