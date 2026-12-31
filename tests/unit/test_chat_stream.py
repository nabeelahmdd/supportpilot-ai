import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.main import create_app
from supportpilot_ai.modules.chat import get_chat_chain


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
