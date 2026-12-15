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
