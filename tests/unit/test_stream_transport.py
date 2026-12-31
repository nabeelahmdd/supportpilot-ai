import asyncio
import json

import pytest
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app
from supportpilot_ai.modules.chat import get_chat_chain, get_chat_fallback


@pytest.mark.parametrize("mode", ["blocked", "disconnect"])
def test_transport_releases_producer(mode, monkeypatch):
    monkeypatch.setattr(get_settings(), "stream_send_seconds", 0.1)
    monkeypatch.setattr(get_settings(), "stream_batch_bytes", 4)

    async def scenario():
        started = asyncio.Event()
        closed = asyncio.Event()
        messages = []
        count = 0

        async def model(payload):
            nonlocal count
            try:
                while True:
                    count += 1
                    yield "text"
            finally:
                closed.set()

        app = create_app()
        app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(model)
        app.dependency_overrides[get_chat_fallback] = lambda: None
        body = json.dumps({"query": "Hi"}).encode()
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body}
            await started.wait()
            if mode == "blocked":
                await asyncio.Event().wait()
            return {"type": "http.disconnect"}

        async def send(message):
            messages.append(message)
            if message["type"] == "http.response.body":
                started.set()
                await asyncio.Event().wait()

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "method": "POST",
            "path": "/api/v1/chat/stream",
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")],
        }
        await asyncio.wait_for(app(scope, receive, send), 2)
        assert started.is_set()
        await asyncio.wait_for(closed.wait(), 1)
        assert 1 <= count <= 15
        assert len(messages) == 2

    asyncio.run(scenario())
