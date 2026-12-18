import numpy as np

from agent.explainer.render import voice


def test_spoken_substitutions_do_not_touch_screen_text():
    s = voice.speakable("In 1993, GTX 580 scored 15.3 percent, said the U.S. firm about CUDA in 2025.")
    assert "nineteen 93" in s and "G T X five eighty" in s and "15 point 3" in s
    assert "U S" in s and "Cooda" in s and "twenty 25" in s


def test_trim_silence_keeps_speech_and_drops_edges():
    sr = voice.SAMPLE_RATE
    x = np.zeros(sr * 3, np.float32)
    x[sr:2 * sr] = 0.3 * np.sin(np.linspace(0, 2000, sr))
    y = voice.trim_silence(x)
    assert 0.95 * sr < len(y) < 1.2 * sr
