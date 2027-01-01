import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langchain_core.runnables import Runnable
from langsmith import Client

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability import metrics
from supportpilot_ai.modules.chat.batching import Emit, batched_stream
from supportpilot_ai.modules.llm import execution_scope
from supportpilot_ai.modules.llm.exceptions import LLMUnavailableError
from supportpilot_ai.modules.llm.resilience import TRANSIENT_ERRORS

type TextChain = Runnable[dict[str, object], str]


@asynccontextmanager
async def stream_chat(
    query: str,
    chain: TextChain,
    fallback: TextChain | None = None,
    *,
    tracing: Client | None = None,
) -> AsyncIterator[AsyncIterator[str]]:
    settings = get_settings()

    async def generate(emit: Emit) -> None:
        emitted = False
        loop = asyncio.get_running_loop()
        async with execution_scope("support_chat", tracing) as config:

            async def attempt(model: TextChain) -> None:
                nonlocal emitted
                stream = model.astream({"query": query}, config=config)
                deadline = loop.time() + settings.stream_first_text_seconds
                try:
                    while True:
                        async with asyncio.timeout_at(deadline):
                            chunk = await anext(stream, None)
                        if chunk is None:
                            return
                        if not chunk:
                            continue
                        # Never replay text already accepted by the output buffer.
                        emitted = True
                        await emit(chunk)
                        deadline = loop.time() + settings.stream_idle_seconds
                finally:
                    close = getattr(stream, "aclose", None)
                    if close is not None:
                        await close()

            try:
                await attempt(chain)
            except (*TRANSIENT_ERRORS, TimeoutError):
                if emitted or fallback is None:
                    raise
            if not emitted and fallback is not None:
                metrics.fallbacks.inc()
                await attempt(fallback)
            if not emitted:
                raise LLMUnavailableError()

    async with batched_stream(generate) as batches:
        yield batches
