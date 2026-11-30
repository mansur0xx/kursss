import httpx
import pytest

from app.llm.client import FakeLLMClient, LLMError, OllamaClient


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("POST", "http://ollama:11434/api/chat")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("server error", request=request, response=response)

    def json(self) -> dict:
        return self._payload


def test_sends_schema_and_returns_parsed_json(monkeypatch):
    sent: dict = {}

    def fake_post(url: str, json: dict, timeout: float):
        sent.update(url=url, body=json, timeout=timeout)
        return _FakeResponse({"message": {"content": '{"questions": []}'}})

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OllamaClient("http://ollama:11434/", "qwen2.5-coder:3b", timeout_seconds=5)
    out = client.generate_json("sys", "prompt", {"type": "object"})

    assert out == {"questions": []}
    assert sent["url"] == "http://ollama:11434/api/chat"
    assert sent["body"]["format"] == {"type": "object"}
    assert sent["body"]["stream"] is False
    assert sent["body"]["options"]["temperature"] == 0.2
    assert sent["timeout"] == 5


def test_timeout_becomes_llm_error(monkeypatch):
    def slow_post(*args, **kwargs):
        raise httpx.ReadTimeout("too slow")

    monkeypatch.setattr(httpx, "post", slow_post)
    client = OllamaClient("http://ollama:11434", "qwen2.5-coder:3b", timeout_seconds=1)
    with pytest.raises(LLMError, match="уақыты"):
        client.generate_json("sys", "prompt", {"type": "object"})


def test_http_500_becomes_llm_error(monkeypatch):
    def error_post(*args, **kwargs):
        return _FakeResponse({"error": "boom"}, status_code=500)

    monkeypatch.setattr(httpx, "post", error_post)
    client = OllamaClient("http://ollama:11434", "qwen2.5-coder:3b", timeout_seconds=5)
    with pytest.raises(LLMError):
        client.generate_json("sys", "prompt", {"type": "object"})


def test_status_up_model_missing_down_and_fake(monkeypatch):
    # up
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: _FakeResponse({"models": [{"name": "qwen2.5-coder:3b"}]}),
    )
    assert OllamaClient("http://ollama:11434", "qwen2.5-coder:3b").status() == "up"

    # model-missing
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: _FakeResponse({"models": [{"name": "other:latest"}]}),
    )
    assert OllamaClient("http://ollama:11434", "qwen2.5-coder:3b").status() == "model-missing"

    # down
    def broken_get(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "get", broken_get)
    assert OllamaClient("http://ollama:11434", "qwen2.5-coder:3b").status() == "down"

    # fake
    assert FakeLLMClient().status() == "fake"
