from collections.abc import AsyncIterator

from langchain_core.runnables import Runnable

from supportpilot_ai.modules.llm import execution_scope
from supportpilot_ai.modules.llm.exceptions import LLMUnavailableError


async def stream_chat(
    query: str, chain: Runnable[dict[str, object], str]
) -> AsyncIterator[str]:
    # Never replay a stream. A second generation could duplicate partial text.
    emitted = False
    async with execution_scope("support_chat") as config:
        async for chunk in chain.astream({"query": query}, config=config):
            if chunk:
                emitted = True
                yield chunk
        if not emitted:
            raise LLMUnavailableError()
