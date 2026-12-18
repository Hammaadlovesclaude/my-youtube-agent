"""Qwen3-TTS narration in its own process, so the model's memory is gone before the video renders.

  python -m agent.explainer.render.qwen_worker --jobs voice/qwen_jobs.json

jobs.json: {"model", "speaker", "language", "instruct", "items": [{"path", "text", "chapter"}]}. Writes one WAV
per item (24 kHz mono, silence trimmed, level matched). Loads in float16 on MPS and reloads in float32 only
if the half-precision output is broken (silence, NaN or far too short).
"""
import argparse
import gc
import json
import os
import resource
import sys
import time

import numpy as np

from . import voice

BATCH = int(__import__("os").getenv("QWEN_BATCH", "1"))   # beats per call: a few at a time keeps the voice steady and the memory low


def _load(model_id, dtype):
    import torch
    from qwen_tts import Qwen3TTSModel
    device = "mps" if torch.backends.mps.is_available() and os.getenv("QWEN_DEVICE", "auto") != "cpu" else "cpu"
    if device == "cpu" and dtype != "float32":
        dtype = "float32"   # half precision on CPU is slower and often wrong
    return Qwen3TTSModel.from_pretrained(model_id, device_map=device, dtype=getattr(torch, dtype)), dtype


def _free():
    gc.collect()
    try:
        import torch
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except Exception:  # noqa: BLE001
        pass


def broken(x, text) -> str | None:
    """Why a synthesized beat is unusable, or None."""
    if len(x) == 0 or not np.isfinite(x).all():
        return "empty or NaN audio"
    if float(np.sqrt(np.mean(x ** 2))) < 2e-3:
        return "silent audio"
    seconds = len(x) / voice.SAMPLE_RATE
    if seconds < 0.12 * len(text.split()):
        return f"{seconds:.1f}s is far too short for {len(text.split())} words"
    return None


def _peak_mb():
    out = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)   # bytes on macOS
    try:
        import torch
        return out, torch.mps.driver_allocated_memory() / 1e6
    except Exception:  # noqa: BLE001
        return out, 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    args = ap.parse_args(argv)
    job = json.load(open(args.jobs))
    if os.getenv("QWEN_THREADS"):
        import torch
        torch.set_num_threads(int(os.environ["QWEN_THREADS"]))
    items = job["items"]
    t0 = time.time()
    model, dtype = _load(job["model"], args.dtype)
    print(f"[qwen] model loaded in {time.time() - t0:.0f}s ({dtype})", flush=True)
    done, audio = 0, 0.0
    t1 = time.time()
    for start in range(0, len(items), BATCH):
        chunk = items[start:start + BATCH]
        texts = [it["text"] for it in chunk]
        while True:
            wavs, sr = model.generate_custom_voice(
                text=texts, language=[job["language"]] * len(chunk), speaker=[job["speaker"]] * len(chunk),
                instruct=[job["instruct"]] * len(chunk))
            clips = [np.asarray(w, dtype=np.float32).reshape(-1) for w in wavs]
            problems = [broken(c, t) for c, t in zip(clips, texts)]
            if not any(problems) or dtype == "float32":
                break
            print(f"[qwen] {dtype} output broken ({next(p for p in problems if p)}); reloading in float32", flush=True)
            del model
            _free()
            model, dtype = _load(job["model"], "float32")
        for it, clip, why in zip(chunk, clips, problems):
            if why:
                raise RuntimeError(f"beat still broken in float32: {why}: {it['text'][:60]}")
            clip = voice.level_match(voice.trim_silence(voice.resample(clip, sr)))
            voice.write_wav(it["path"], clip)
            audio += len(clip) / voice.SAMPLE_RATE
        done += len(chunk)
        rss, mps = _peak_mb()
        print(f"[qwen] {done}/{len(items)} beats, {audio:.0f}s of speech in {time.time() - t1:.0f}s "
              f"(x{audio / max(time.time() - t1, 1e-6):.2f} real time), peak RSS {rss:.0f} MB, MPS {mps:.0f} MB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
