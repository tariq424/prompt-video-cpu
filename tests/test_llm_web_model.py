"""DeepSeek web search runs on flash; a request the API rejects is not retried (2026-11-29)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import llm as L  # noqa: E402


def _bare(cfg):
    o = L.LLM.__new__(L.LLM)
    o.cfg, o.provider, o.log = cfg, "deepseek", lambda m: None
    o.tokens_in = o.tokens_out = 0
    return o


def test_an_invalid_request_is_not_retried(monkeypatch):
    o, calls = _bare({}), []
    def bad(*a, **k):
        calls.append(1); raise RuntimeError("Error code: 400 - {'type': 'invalid_request_error'}")
    monkeypatch.setattr(o, "_chat", bad)
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError):
        o.chat("s", "u", web=True)
    assert calls == [1]


def test_web_search_uses_the_flash_model(monkeypatch):
    import anthropic
    seen = {}
    class Msg:
        content = [type("B", (), {"type": "text", "text": "found it"})()]
        usage = type("U", (), {"input_tokens": 1, "output_tokens": 1})()
    class Client:
        def __init__(self, **k): self.messages = self
        def create(self, **k): seen.update(k); return Msg()
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    o = _bare({"deepseek_api_key": "x", "deepseek_base_url": "http://x", "deepseek_model": "deepseek-v4-pro"})
    assert o._chat_web("s", "u", 100) == "found it" and seen["model"] == "deepseek-v4-flash"
