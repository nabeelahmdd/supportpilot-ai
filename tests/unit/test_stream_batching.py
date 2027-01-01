import asyncio

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.chat.batching import batched_stream


def test_bounded_unicode_batches_and_flush(monkeypatch):
    monkeypatch.setattr(get_settings(), "stream_batch_bytes", 5)
    monkeypatch.setattr(get_settings(), "stream_flush_ms", 20)

    async def scenario():
        release = asyncio.Event()

        async def source(emit):
            await emit("a")
            await emit("b")
            await emit("c")
            await release.wait()
            await emit("😀😀!")

        async with batched_stream(source) as chunks:
            assert await anext(chunks) == "a"
            assert await asyncio.wait_for(anext(chunks), 1) == "bc"
            release.set()
            assert [chunk async for chunk in chunks] == ["😀", "😀!"]

    asyncio.run(scenario())


def test_full_queue_disconnect_closes_source():
    async def scenario():
        closed = asyncio.Event()
        blocked = asyncio.Event()
        count = 0

        async def source(emit):
            nonlocal count
            try:
                while True:
                    count += 1
                    if count == 2:
                        blocked.set()
                    await emit("some text")
            finally:
                closed.set()

        async with batched_stream(source):
            await asyncio.wait_for(blocked.wait(), 1)
            assert count == 2
        assert closed.is_set()

    asyncio.run(scenario())


def test_deadline_while_waiting_for_queue_space(monkeypatch):
    import pytest
    from langchain_core.runnables import RunnableLambda

    from supportpilot_ai.modules.chat import stream_chat
    from supportpilot_ai.modules.llm.exceptions import LLMTimeoutError

    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 0.1)

    async def scenario():
        closed = asyncio.Event()

        async def source(payload):
            try:
                yield "first"
                yield "blocked"
            finally:
                closed.set()

        async with stream_chat("hi", RunnableLambda(source)) as chunks:
            await asyncio.wait_for(closed.wait(), 2)
            assert await anext(chunks) == "first"
            with pytest.raises(LLMTimeoutError):
                await asyncio.wait_for(anext(chunks), 1)

    asyncio.run(scenario())


def test_cancelled_source_wakes_consumer_after_pending_text():
    import pytest

    from supportpilot_ai.modules.llm.exceptions import LLMUnavailableError

    async def source(emit):
        await emit("partial")
        raise asyncio.CancelledError

    async def scenario():
        async with batched_stream(source) as chunks:
            assert await anext(chunks) == "partial"
            with pytest.raises(LLMUnavailableError):
                await anext(chunks)

    asyncio.run(asyncio.wait_for(scenario(), timeout=1))
