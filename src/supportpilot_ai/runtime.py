"""One resource owner per application lifespan or CLI invocation."""

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from langsmith import Client
from redis.asyncio import Redis

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.infrastructure.observability.tracing import (
    build_tracing_client,
    close_tracing,
)
from supportpilot_ai.infrastructure.redis import build_redis
from supportpilot_ai.modules.chat.chain import build_chat_chain
from supportpilot_ai.modules.llm import build_fallback_model, build_primary_model
from supportpilot_ai.modules.llm.exceptions import LLMConfigurationError
from supportpilot_ai.modules.ticket_classification.chain import (
    build_classification_chain,
)
from supportpilot_ai.modules.ticket_classification.schemas import TicketClassification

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

    def require_ai(self) -> AIChains:
        if self.ai is None:
            raise LLMConfigurationError()
        return self.ai


def _register_model(stack: AsyncExitStack, model: BaseChatModel) -> None:
    # LangChain shares the synchronous OpenAI transport across instances.
    root = getattr(model, "root_async_client", None)
    if root is not None:
        stack.push_async_callback(root.close)
    elif (client := getattr(model, "client", None)) is not None and hasattr(
        client, "aio"
    ):
        stack.callback(client.close)
        stack.push_async_callback(client.aio.aclose)


@asynccontextmanager
async def create_runtime(*, require_ai: bool = False) -> AsyncIterator[Runtime]:
    async with AsyncExitStack() as stack:
        redis = build_redis()
        if redis is not None:
            stack.push_async_callback(redis.aclose)
        tracing = build_tracing_client()
        if tracing is not None:
            stack.callback(close_tracing, tracing)

        # Roll back a partially built model pair even when offline mode is allowed.
        ai = None
        async with AsyncExitStack() as models:
            try:
                primary = build_primary_model()
                _register_model(models, primary)
                fallback = build_fallback_model()
                if fallback is not None:
                    _register_model(models, fallback)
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
        yield Runtime(redis, tracing, ai)
