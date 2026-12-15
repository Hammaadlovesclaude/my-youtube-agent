"""Backup Gemini key and the reader fallback for sites that 403 GitHub runners."""
import requests

from agent import llm
from agent.longform import news


class _Resp:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


def test_backup_key_used_after_first_key_runs_out(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "k1")
    monkeypatch.setenv("GEMINI_API_KEY_2", "k2")
    monkeypatch.setenv("GEMINI_MODELS", "m1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(llm.usage, "take", lambda *a, **k: None)
    seen = []

    def fake(model, prompt, system, want_json, temperature, timeout, images=None, key=None):
        seen.append(key)
        if key == "k1":
            raise llm._HTTPFailure(429, "quota")
        return "hi"

    monkeypatch.setattr(llm, "_gemini", fake)
    assert llm.generate("p") == "hi"
    assert seen == ["k1", "k2"]


def test_same_key_twice_is_asked_once(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k1")
    monkeypatch.setenv("GEMINI_API_KEY_2", "k1")
    assert llm._gemini_keys() == ["k1"]


def test_blocked_article_comes_through_reader(monkeypatch):
    page = ("<html><meta property=\"og:title\" content=\"T\"><article>"
            + "word " * 200 + "</article></html>")
    calls = []

    def fake_get(url, headers=None, timeout=None, allow_redirects=True):
        calls.append(url)
        if url.startswith(news.READER_URL):
            assert headers == {"X-Return-Format": "html"}
            return _Resp(200, page)
        return _Resp(403)

    monkeypatch.setattr(news.requests, "get", fake_get)
    art = news.fetch_article("https://appleinsider.com/a")
    assert art["title"] == "T" and len(art["text"]) > 400
    assert calls == ["https://appleinsider.com/a", news.READER_URL + "https://appleinsider.com/a"]


def test_404_is_not_sent_to_reader(monkeypatch):
    monkeypatch.setattr(news.requests, "get", lambda url, **k: _Resp(404))
    try:
        news.fetch_article("https://x.com/a")
    except requests.HTTPError:
        return
    raise AssertionError("404 should raise")
