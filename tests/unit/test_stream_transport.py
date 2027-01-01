import asyncio
import json

import pytest
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.api.dependencies import get_chat_chain, get_chat_fallback
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app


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
        async with app.router.lifespan_context(app):
            await asyncio.wait_for(app(scope, receive, send), 2)
        assert started.is_set()
        await asyncio.wait_for(closed.wait(), 1)
        assert 1 <= count <= 15
        assert len(messages) == 2
        assert app.state.stream_slots.borrowed_tokens == 0

    asyncio.run(scenario())


def test_worker_limit_rejects_before_headers_and_releases(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(get_settings(), "stream_worker_limit", 1)
    app = create_app()
    calls = []

    async def model(payload):
        calls.append(1)
        yield "ok"

    app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(model)
    app.dependency_overrides[get_chat_fallback] = lambda: None
    slots = app.state.stream_slots
    with TestClient(app) as client:
        client.portal.call(slots.acquire_on_behalf_of_nowait, "occupied")
        try:
            response = client.post("/api/v1/chat/stream", json={"query": "Hi"})
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "stream_capacity"
            assert not calls
        finally:
            client.portal.call(slots.release_on_behalf_of, "occupied")
        assert (
            client.post("/api/v1/chat/stream", json={"query": "Hi"}).status_code == 200
        )
        assert calls == [1]
        assert slots.borrowed_tokens == 0


def test_distributed_limit_rejects_redis_outage(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(get_settings(), "stream_global_limit", 1)
    app = create_app()
    app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(lambda _: "ok")
    app.dependency_overrides[get_chat_fallback] = lambda: None
    from unittest.mock import AsyncMock, patch

    from redis.exceptions import RedisError

    redis = AsyncMock()
    redis.eval.side_effect = RedisError("unavailable")
    with (
        patch("supportpilot_ai.runtime.build_redis", return_value=redis),
        TestClient(app) as client,
    ):
        response = client.post("/api/v1/chat/stream", json={"query": "q"})
        assert response.status_code == 503
        assert app.state.stream_slots.borrowed_tokens == 0
