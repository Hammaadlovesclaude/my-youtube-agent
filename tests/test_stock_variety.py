import pytest

from agent.longform import media


class _R:
    def __init__(self, data=None):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data

    def iter_content(self, n):
        return [b"x"]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_stock_clip_never_repeats_a_clip(monkeypatch, tmp_path):
    vids = [{"id": i, "user": {"name": f"u{i}"},
             "video_files": [{"width": 1920, "height": 1080, "link": f"http://x/{i}"}]} for i in (1, 2, 3)]
    monkeypatch.setattr(media.config, "PEXELS_API_KEY", "k")
    monkeypatch.setattr(media.usage, "take", lambda *_: None)
    monkeypatch.setattr(media.requests, "get", lambda url, **kw: _R({"videos": vids}))
    media._stock_used.clear()
    credits = [media.stock_clip("mac mini", str(tmp_path / f"{n}.mp4"))["credit"] for n in range(3)]
    assert credits == ["Pexels: u1", "Pexels: u2", "Pexels: u3"]
    assert media.stock_clip("mac mini", str(tmp_path / "4.mp4"))["credit"] == "Pexels: u1"


def _one_clip_pools(clip):
    class Pools:
        def __init__(self, *a):
            pass

        def gather(self, names, rumored=frozenset()):
            pass

        def pool(self, name):
            return [clip]

    return Pools


def test_one_clip_pool_does_not_fill_the_video(monkeypatch, tmp_path):
    clip = {"type": "video", "path": "/p/only.mp4", "credit": "Pexels: one"}
    searched = []
    monkeypatch.setattr(media, "_Pools", _one_clip_pools(clip))
    monkeypatch.setattr(media, "auto_cut", lambda s: 0)
    monkeypatch.setattr(media.match, "has_model", lambda name: True)
    monkeypatch.setattr(media, "stock_clip", lambda q, p: searched.append(q))
    script = {"chapters": [{"visuals": [{"kind": "product", "product": "Mac mini"} for _ in range(6)]}]}
    media.resolve(script, str(tmp_path))
    visuals = script["chapters"][0]["visuals"]
    assert searched == []                       # never b-roll for a product name
    assert [v["kind"] for v in visuals] == ["product"] * media.MAX_REPEATS + ["card"] * (6 - media.MAX_REPEATS)
    assert [v["asset"]["path"] for v in visuals[:media.MAX_REPEATS]] == ["/p/only.mp4"] * media.MAX_REPEATS
    assert all(v["title"] == "Mac mini" for v in visuals[media.MAX_REPEATS:])


def test_cuts_added_by_the_editor_are_dropped_once_the_pictures_are_used_up(monkeypatch, tmp_path):
    clip = {"type": "video", "path": "/p/only.mp4", "credit": "Pexels: one"}
    monkeypatch.setattr(media, "_Pools", _one_clip_pools(clip))
    monkeypatch.setattr(media, "auto_cut", lambda s: 0)
    monkeypatch.setattr(media.match, "has_model", lambda name: True)
    monkeypatch.setattr(media, "stock_clip", lambda q, p: pytest.fail("stock search for a product"))
    script = {"chapters": [{"visuals": [{"kind": "product", "product": "Mac mini", "auto": True} for _ in range(4)]}]}
    media.resolve(script, str(tmp_path))
    assert len(script["chapters"][0]["visuals"]) == media.MAX_REPEATS
