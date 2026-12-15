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


def test_one_clip_pool_does_not_fill_the_video(monkeypatch, tmp_path):
    clip = {"type": "video", "path": "/p/only.mp4", "credit": "Pexels: one"}

    class Pools:
        def __init__(self, *a):
            pass

        def gather(self, names):
            pass

        def pool(self, name):
            return [clip]

    n = iter(range(100))
    monkeypatch.setattr(media, "_Pools", Pools)
    monkeypatch.setattr(media, "auto_cut", lambda s: 0)
    monkeypatch.setattr(media.match, "has_model", lambda name: True)
    monkeypatch.setattr(media, "stock_clip", lambda q, p: {"type": "video", "path": f"/s/{next(n)}.mp4",
                                                          "credit": "Pexels: s"})
    script = {"chapters": [{"visuals": [{"kind": "product", "product": "Mac mini"} for _ in range(6)]}]}
    media.resolve(script, str(tmp_path))
    leads = [v["asset"]["path"] for v in script["chapters"][0]["visuals"]]
    assert leads.count("/p/only.mp4") == media.MAX_REPEATS
    assert len(set(leads)) == 6 - media.MAX_REPEATS + 1


def test_repeat_when_no_fresh_broll(monkeypatch, tmp_path):
    clip = {"type": "video", "path": "/p/only.mp4", "credit": "Pexels: one"}

    class Pools:
        def __init__(self, *a):
            pass

        def gather(self, names):
            pass

        def pool(self, name):
            return [clip]

    monkeypatch.setattr(media, "_Pools", Pools)
    monkeypatch.setattr(media, "auto_cut", lambda s: 0)
    monkeypatch.setattr(media.match, "has_model", lambda name: True)
    monkeypatch.setattr(media, "stock_clip", lambda q, p: None)
    script = {"chapters": [{"visuals": [{"kind": "product", "product": "Mac mini"} for _ in range(4)]}]}
    media.resolve(script, str(tmp_path))
    assert [v["kind"] for v in script["chapters"][0]["visuals"]] == ["product"] * 4
