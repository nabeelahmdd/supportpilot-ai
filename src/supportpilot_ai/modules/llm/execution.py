import asyncio

from langchain_core.exceptions import ModelError, ModelRateLimitError, ModelTimeoutError
from langchain_core.runnables import Runnable

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm.exceptions import (
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)


async def execute_chain[Input, Output](
    chain: Runnable[Input, Output],
    payload: Input,
) -> Output:
    settings = get_settings()

    try:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            return await chain.ainvoke(payload)

    except (TimeoutError, ModelTimeoutError) as exc:
        raise LLMTimeoutError() from exc

    except ModelRateLimitError as exc:
        raise LLMRateLimitError() from exc
    except ModelError as exc:
        raise LLMUnavailableError() from exc
