"""A real loopback socket exercises disconnects hidden by buffered test clients."""

import asyncio
import socket

import httpx
import uvicorn
from langchain_core.runnables import RunnableLambda

from supportpilot_ai.api.dependencies import get_chat_chain, get_chat_fallback
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app


def test_client_closes_after_first_event(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "stream_global_limit", 0)
    monkeypatch.setattr(settings, "langsmith_tracing", False)
    monkeypatch.setattr(settings, "stream_worker_limit", 1)

    async def scenario():
        closed = asyncio.Event()

        async def provider(payload):
            try:
                yield "first"
                await asyncio.Event().wait()
            finally:
                closed.set()

        app = create_app()
        app.dependency_overrides[get_chat_chain] = lambda: RunnableLambda(provider)
        app.dependency_overrides[get_chat_fallback] = lambda: None
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1/chat/stream"
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    log_level="error",
                    lifespan="on",
                    ws="none",
                    timeout_graceful_shutdown=2,
                )
            )
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                async with asyncio.timeout(5):
                    while not server.started:
                        if task.done():
                            await task
                            raise RuntimeError("Server did not start")
                        await asyncio.sleep(0.01)
                    async with httpx.AsyncClient(trust_env=False) as client:
                        async with client.stream(
                            "POST", url, json={"query": "hello"}
                        ) as response:
                            assert await anext(response.aiter_lines()) == "event: token"
                            assert app.state.stream_slots.borrowed_tokens == 1
                    await closed.wait()
                    while app.state.stream_slots.borrowed_tokens:
                        await asyncio.sleep(0.01)
            finally:
                server.should_exit = True
                await task

    asyncio.run(scenario())
