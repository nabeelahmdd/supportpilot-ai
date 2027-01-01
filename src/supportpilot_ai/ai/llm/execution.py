import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langchain_core.exceptions import (
    ModelAuthenticationError,
    ModelError,
    ModelInvalidRequestError,
    ModelNotFoundError,
    ModelPermissionDeniedError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
)
from langchain_core.runnables import Runnable, RunnableConfig
from langsmith import Client

from supportpilot_ai.ai.llm.budget import deadline
from supportpilot_ai.ai.llm.exceptions import (
    LLMConfigurationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMRefusalError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from supportpilot_ai.core import get_settings
from supportpilot_ai.infrastructure.observability import trace_run


async def execute_chain[Input, Output](
    chain: Runnable[Input, Output],
    payload: Input,
    *,
    run_name: str = "llm_execution",
    tracing: Client | None = None,
) -> Output:
    async with execution_scope(run_name, tracing) as config:
        return await chain.ainvoke(payload, config=config)


@asynccontextmanager
async def execution_scope(
    run_name: str, tracing: Client | None = None
) -> AsyncIterator[RunnableConfig]:
    settings = get_settings()

    total = settings.llm_timeout_seconds
    # Leave time for serialization and the final transport write.
    end = asyncio.get_running_loop().time() + total - min(2.0, total * 0.1)
    token = deadline.set(end)
    try:
        async with asyncio.timeout_at(end):
            with trace_run(run_name, tracing) as config:
                yield config

    except (TimeoutError, ModelTimeoutError) as exc:
        raise LLMTimeoutError() from exc

    except ModelRateLimitError as exc:
        raise LLMRateLimitError() from exc
    except (
        ModelAuthenticationError,
        ModelPermissionDeniedError,
        ModelNotFoundError,
    ) as exc:
        raise LLMConfigurationError() from exc
    except ModelRefusalError as exc:
        raise LLMRefusalError() from exc
    except ModelInvalidRequestError as exc:
        raise LLMInvalidRequestError() from exc
    except ModelError as exc:
        raise LLMUnavailableError() from exc
    finally:
        deadline.reset(token)
