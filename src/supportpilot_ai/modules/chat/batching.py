"""Bound pending text while allowing a timed flush during a provider pause."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterator
from contextlib import aclosing, asynccontextmanager, suppress

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability import metrics
from supportpilot_ai.modules.llm.exceptions import LLMUnavailableError

type Emit = Callable[[str], Awaitable[None]]
type Item = str | Exception | None


def _split(text: str, limit: int) -> Iterator[str]:
    # Split only at code point boundaries, including for a single large SDK chunk.
    start = size = 0
    for index, char in enumerate(text):
        width = len(char.encode())
        if size + width > limit:
            yield text[start:index]
            start, size = index, 0
        size += width
    if size:
        yield text[start:]


async def _batches(
    queue: asyncio.Queue[Item], limit: int, delay: float
) -> AsyncGenerator[str]:
    first = True
    buffer = ""
    deadline = 0.0
    loop = asyncio.get_running_loop()
    while True:
        if buffer and loop.time() >= deadline:
            yield buffer
            buffer = ""
        try:
            async with asyncio.timeout_at(deadline if buffer else None):
                item = await queue.get()
        except TimeoutError:
            continue
        if not isinstance(item, str):
            if buffer:
                yield buffer
            if isinstance(item, Exception):
                raise item
            return
        if first:
            first = False
            yield item
            continue
        if buffer and len(buffer.encode()) + len(item.encode()) > limit:
            yield buffer
            buffer = ""
        if not buffer:
            deadline = loop.time() + delay
        buffer += item
        if len(buffer.encode()) == limit:
            yield buffer
            buffer = ""


@asynccontextmanager
async def batched_stream(
    generate: Callable[[Emit], Awaitable[None]],
) -> AsyncIterator[AsyncIterator[str]]:
    settings = get_settings()
    limit = settings.stream_batch_bytes
    queue: asyncio.Queue[Item] = asyncio.Queue(maxsize=1)

    async def emit(chunk: str) -> None:
        for part in _split(chunk, limit):
            if queue.full():
                with metrics.queue_wait.time():
                    await queue.put(part)
            else:
                queue.put_nowait(part)

    closing = False

    async def produce() -> None:
        try:
            await generate(emit)
        except asyncio.CancelledError:
            # An upstream cancellation must wake a connected consumer.
            # On disconnect nobody remains to drain a full queue.
            if not closing:
                await queue.put(LLMUnavailableError())
            raise
        except Exception as exc:
            await queue.put(exc)
        else:
            await queue.put(None)

    producer = asyncio.create_task(produce())
    try:
        async with aclosing(
            _batches(queue, limit, settings.stream_flush_ms / 1000)
        ) as batches:
            yield batches
    finally:
        closing = True
        producer.cancel()
        with suppress(asyncio.CancelledError):
            await producer
