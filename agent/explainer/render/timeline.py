"""Pure beat-timing: audio durations -> frame-aligned beat timeline."""
import math

FPS = 30
BEAT_GAP = 0.15
CHAPTER_GAP = 0.50
LEAD = 0.40       # silence before the first word
TAIL = 2.50       # silence after the last word (end card + music fade)


def build_timeline(durations, fps=FPS, beat_gap=BEAT_GAP, chapter_gap=CHAPTER_GAP, lead=LEAD, tail=TAIL):
    """durations: list (per chapter) of lists (per beat) of audio seconds.
    Each beat's audio starts on a frame boundary; its visual runs from its audio start
    (the first beat from frame 0) to the next beat's audio start (the last beat to the end)."""
    beats = []
    cursor = int(round(lead * fps))
    flat = [(ci, bi, d) for ci, ch in enumerate(durations) for bi, d in enumerate(ch)]
    for n, (ci, bi, d) in enumerate(flat):
        start_f = cursor
        audio_end = start_f / fps + d
        beats.append({"index": n, "chapter": ci, "beat": bi, "audio_dur": d, "audio_start_frame": start_f})
        if n + 1 < len(flat):
            gap = chapter_gap if flat[n + 1][0] != ci else beat_gap
            cursor = int(math.ceil((audio_end + gap) * fps - 1e-9))
        else:
            total = int(math.ceil((audio_end + tail) * fps - 1e-9))
    for n, b in enumerate(beats):
        b["start_frame"] = 0 if n == 0 else b["audio_start_frame"]
        b["end_frame"] = beats[n + 1]["audio_start_frame"] if n + 1 < len(beats) else total
        b["start"] = b["start_frame"] / fps
        b["end"] = b["end_frame"] / fps
        b["audio_start"] = b["audio_start_frame"] / fps
    return {"fps": fps, "total_frames": total, "duration": total / fps, "beats": beats}
