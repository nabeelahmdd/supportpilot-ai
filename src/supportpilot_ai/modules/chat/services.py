from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langchain_core.runnables import Runnable

from supportpilot_ai.modules.chat.batching import Emit, batched_stream
from supportpilot_ai.modules.llm import execution_scope
from supportpilot_ai.modules.llm.exceptions import LLMUnavailableError


@asynccontextmanager
async def stream_chat(
    query: str, chain: Runnable[dict[str, object], str]
) -> AsyncIterator[AsyncIterator[str]]:
    async def generate(emit: Emit) -> None:
        emitted = False
        async with execution_scope("support_chat") as config:
            async for chunk in chain.astream({"query": query}, config=config):
                if chunk:
                    emitted = True
                    await emit(chunk)
            if not emitted:
                raise LLMUnavailableError()

    async with batched_stream(generate) as batches:
        yield batches
