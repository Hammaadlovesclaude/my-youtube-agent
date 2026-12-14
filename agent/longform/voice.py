"""
Narration for long-form videos.

Primary: Gemini TTS (free tier), steered with a style prompt so it sounds like
an excited tech YouTuber rather than a screen reader.
Fallback: edge-tts with Microsoft's newer conversational voices.

A video never mixes two voices: if Gemini fails on any chapter, every chapter
is re-spoken with the fallback.

Gemini's free TTS quota is small (about 10 requests a day, 3 a minute, per
forum reports from 2026-11), so one request is made per chapter and the calls
are spaced out. One long-form video a day fits; Shorts reuse its audio.
"""
import asyncio
import base64
import os
import re
import subprocess
import time
import wave

import requests

GEMINI_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_TTS_MODELS = ("gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts")
# Gemini prebuilt voices with energy suited to tech commentary.
GEMINI_VOICE = os.getenv("GEMINI_TTS_VOICE", "Puck")
STYLE = os.getenv("GEMINI_TTS_STYLE",
                  "Read this like an enthusiastic, confident tech YouTuber talking to "
                  "a friend: upbeat, natural pacing, slight excitement on big reveals, "
                  "never robotic")
EDGE_VOICE = os.getenv("EDGE_TTS_VOICE", "en-US-AndrewMultilingualNeural")
EDGE_RATE = os.getenv("EDGE_TTS_RATE", "+6%")
SAMPLE_RATE = 24000
# 3 requests/minute on the free tier.
MIN_SECONDS_BETWEEN_CALLS = float(os.getenv("GEMINI_TTS_SPACING", "21"))


class VoiceError(RuntimeError):
    pass


def _write_wav(pcm: bytes, path: str, rate: int = SAMPLE_RATE) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


def duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def _gemini_tts(text: str, out_path: str, model: str) -> None:
    body = {
        "contents": [{"parts": [{"text": f"{STYLE}:\n\n{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}}},
        },
    }
    r = requests.post(GEMINI_TTS_URL.format(model=model),
                      params={"key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=300)
    if r.status_code != 200:
        raise VoiceError(f"{model} HTTP {r.status_code}: {r.text[:200]}")
    try:
        part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    except (KeyError, IndexError) as e:
        raise VoiceError(f"{model} returned no audio: {r.text[:200]}") from e
    rate = SAMPLE_RATE
    m = re.search(r"rate=(\d+)", part.get("mimeType", ""))
    if m:
        rate = int(m.group(1))
    _write_wav(base64.b64decode(part["data"]), out_path, rate)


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


def _normalize(path: str) -> None:
    """Loudness-normalise to YouTube's -14 LUFS and trim edge silence."""
    tmp = path + ".norm.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", path, "-af",
        "silenceremove=start_periods=1:start_threshold=-50dB,"
        "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,apad=pad_dur=0.35",
        "-ar", str(SAMPLE_RATE), "-ac", "1", tmp], check=True)
    os.replace(tmp, path)


def narrate(chapters: list[dict], workdir: str) -> dict:
    """Writes chapter_{n}.wav for every chapter and sets ch['audio_path'] and
    ch['duration']. Returns {"engine": ..., "voice": ...}."""
    texts = [ch["narration"] for ch in chapters]
    paths = [os.path.join(workdir, f"chapter_{n}.wav") for n in range(len(chapters))]

    engine = None
    if os.getenv("GEMINI_API_KEY") and os.getenv("LONGFORM_TTS", "gemini") == "gemini":
        models = [m.strip() for m in os.getenv("GEMINI_TTS_MODELS", "").split(",") if m.strip()] \
            or list(DEFAULT_TTS_MODELS)
        for model in models:
            try:
                last = 0.0
                for text, path in zip(texts, paths):
                    wait = MIN_SECONDS_BETWEEN_CALLS - (time.time() - last)
                    if last and wait > 0:
                        time.sleep(wait)
                    last = time.time()
                    _gemini_tts(text, path, model)
                engine = {"engine": "gemini", "model": model, "voice": GEMINI_VOICE}
                break
            except (VoiceError, requests.RequestException) as e:
                print(f"[voice] Gemini TTS {model} failed, trying next: {e}")
    if engine is None:
        print(f"[voice] using edge-tts {EDGE_VOICE}")
        for text, path in zip(texts, paths):
            _edge_tts(text, path)
        engine = {"engine": "edge-tts", "voice": EDGE_VOICE}

    for ch, path in zip(chapters, paths):
        _normalize(path)
        ch["audio_path"] = path
        ch["duration"] = duration(path)
    return engine
