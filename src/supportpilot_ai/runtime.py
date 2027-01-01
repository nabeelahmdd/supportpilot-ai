"""One resource owner per application lifespan or CLI invocation."""

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

from anyio import CapacityLimiter
from langchain_core.runnables import Runnable
from langsmith import Client
from redis.asyncio import Redis

from supportpilot_ai.ai.llm import (
    LLMConfigurationError,
    build_models,
)
from supportpilot_ai.core import get_settings
from supportpilot_ai.infrastructure import build_redis
from supportpilot_ai.infrastructure.observability import (
    build_tracing_client,
    close_tracing,
)
from supportpilot_ai.modules.chat import build_chat_chain
from supportpilot_ai.modules.ticket_classification import (
    ClassificationCapacity,
    TicketClassification,
    build_classification_chain,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AIChains:
    classification: Runnable[dict[str, object], TicketClassification]
    chat: Runnable[dict[str, object], str]
    fallback: Runnable[dict[str, object], str] | None


@dataclass(frozen=True, slots=True)
class Runtime:
    redis: Redis | None
    tracing: Client | None
    ai: AIChains | None
    classification_capacity: ClassificationCapacity

    def require_ai(self) -> AIChains:
        if self.ai is None:
            raise LLMConfigurationError()
        return self.ai


@asynccontextmanager
async def create_runtime(*, require_ai: bool = False) -> AsyncIterator[Runtime]:
    async with AsyncExitStack() as stack:
        redis = build_redis()
        settings = get_settings()
        if redis is None and (
            settings.stream_global_limit or settings.classification_global_limit
        ):
            raise ValueError("Shared capacity limits require REDIS_URL")
        if redis is not None:
            stack.push_async_callback(redis.aclose)
        tracing = build_tracing_client()
        if tracing is not None:
            stack.callback(close_tracing, tracing)

        # Roll back a partially built model pair even when offline mode is allowed.
        ai = None
        async with AsyncExitStack() as models:
            try:
                primary, fallback = build_models(models)
                ai = AIChains(
                    classification=build_classification_chain(
                        primary, fallback, redis=redis
                    ),
                    chat=build_chat_chain(primary),
                    fallback=build_chat_chain(fallback)
                    if fallback is not None
                    else None,
                )
            except LLMConfigurationError:
                if require_ai or get_settings().require_models:
                    raise
                logger.warning(
                    "AI disabled due to missing or invalid model configuration"
                )
            else:
                stack.push_async_callback(models.pop_all().aclose)
        slots = CapacityLimiter(get_settings().classification_worker_limit)
        yield Runtime(redis, tracing, ai, ClassificationCapacity(slots, redis))
