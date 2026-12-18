import os

import pytest

from agent.explainer import assets, schema


def photo_beats(edl):
    return [b for b in schema.beats(edl) if b["visual"]["type"] == "photo"]


def resolved(edl):
    for i, b in enumerate(photo_beats(edl)):
        b["visual"].update(asset=f"photo_{i:02d}", url=f"https://x/{i}.jpg",
                           credit={"title": "t", "author": "a", "license": "CC0", "page": f"https://p/{i}"})
    return edl


def test_photos_are_downloaded_once(edl, tmp_path):
    seen = []

    def download(url, path):
        seen.append(url)
        open(path, "wb").write(b"x")
        return path
    resolved(edl)
    assert assets.prepare(edl, str(tmp_path), download) == []
    assert len(os.listdir(tmp_path)) == 8
    assets.prepare(edl, str(tmp_path), download)
    assert len(seen) == 8                                    # a re-run finds the files and downloads nothing


def test_a_photo_that_will_not_download_becomes_a_motion_graphic_never_a_missing_frame(edl, tmp_path):
    resolved(edl)
    bad = {b["visual"]["url"] for b in photo_beats(edl)[:3]}

    def download(url, path):
        if url in bad:
            return None
        open(path, "wb").write(b"x")
        return path
    log = assets.prepare(edl, str(tmp_path), download)
    assert len(log) == 3
    flat = schema.beats(edl)
    assert sum(1 for b in flat if b["visual"]["type"] == "photo") == 5
    for b in flat:
        v = b["visual"]
        if v["type"] == "photo":
            assert os.path.exists(tmp_path / f"{v['asset']}.jpg")
    for a, b in zip(flat, flat[1:]):
        assert schema.visual_key(a["visual"]) != schema.visual_key(b["visual"])
    assert schema.validate(edl)[0] == [] or all("photo beats" in e for e in schema.validate(edl)[0])


def test_a_refused_host_is_asked_again_after_a_pause(monkeypatch):
    from agent.longform import media
    sleeps, calls = [], []

    def download(url, path):
        calls.append(url)
        if len(calls) < 3:
            media._host_refused.add("upload.wikimedia.org")     # what media._download does after a 429
            return None
        return path
    monkeypatch.setattr(media, "_download", download)
    monkeypatch.setattr(assets.time, "sleep", lambda s: sleeps.append(s))
    assert assets.fetch("https://upload.wikimedia.org/a.jpg", "/tmp/x.jpg") == "/tmp/x.jpg"
    assert sleeps == [30, 90] and "upload.wikimedia.org" not in media._host_refused


def test_a_plain_failure_is_not_retried(monkeypatch):
    from agent.longform import media
    calls = []
    monkeypatch.setattr(media, "_download", lambda url, path: calls.append(1))
    monkeypatch.setattr(assets.time, "sleep", lambda s: pytest.fail("must not wait"))
    assert assets.fetch("https://example.org/a.jpg", "/tmp/x.jpg") is None and len(calls) == 1
