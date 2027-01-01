import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.api.dependencies import get_chat_chain
from supportpilot_ai.main import create_app


@pytest.mark.parametrize("fail", [False, True])
def test_stream_has_one_terminal_event(fail):
    async def fake(payload):
        yield "hello"
        if fail:
            raise ModelTimeoutError("private message")
        yield " world"

    app = create_app()
    app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(fake)
    with TestClient(app) as client:
        response = client.post("/api/v1/chat/stream", json={"query": "Hi"})
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [s for s in response.text.splitlines() if s.startswith("event:")]
    if fail:
        assert events == ["event: token", "event: error"]
        assert "llm_timeout" in response.text
        assert "private message" not in response.text
    else:
        assert events == ["event: token", "event: token", "event: done"]
        assert " world" in response.text
    assert response.headers["X-Request-ID"] in response.text


@pytest.mark.parametrize("mode", ["empty", "timeout", "idle", "partial"])
def test_switch_only_before_first_text(monkeypatch, mode):
    import asyncio

    from supportpilot_ai.api.dependencies import get_chat_fallback
    from supportpilot_ai.core.config import get_settings

    monkeypatch.setattr(get_settings(), "stream_first_text_seconds", 0.1)
    monkeypatch.setattr(get_settings(), "stream_idle_seconds", 0.1)
    calls = []

    async def primary(payload):
        yield ""
        if mode in ("partial", "idle"):
            yield "started"
        if mode in ("timeout", "idle"):
            await asyncio.sleep(5)
        if mode == "partial":
            raise ModelTimeoutError("offline")

    async def fallback(payload):
        calls.append(1)
        yield "recovered"

    app = create_app()
    app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(primary)
    app.dependency_overrides[get_chat_fallback] = lambda: RunnableLambda(fallback)
    with TestClient(app) as client:
        text = client.post("/api/v1/chat/stream", json={"query": "Hi"}).text
    if mode in ("empty", "timeout"):
        assert calls == [1]
        assert "recovered" in text and "event: done" in text
    else:
        assert calls == []
        assert "started" in text and "llm_timeout" in text


def test_chat_builder_accepts_injected_model():
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from supportpilot_ai.modules.chat.chain import build_chat_chain

    chain = build_chat_chain(FakeListChatModel(responses=["reply"]))
    assert chain.invoke({"query": "hello"}) == "reply"
