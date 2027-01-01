from typing import cast

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from redis.asyncio import Redis

from supportpilot_ai.modules.llm.breaker import protect_primary
from supportpilot_ai.modules.llm.resilience import TRANSIENT_ERRORS
from supportpilot_ai.modules.ticket_classification.prompts import (
    classification_prompt,
)
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)


def build_classification_chain(
    model: BaseChatModel,
    fallback: BaseChatModel | None = None,
    *,
    redis: Redis | None = None,
) -> Runnable[dict[str, object], TicketClassification]:
    structured_model = model.with_structured_output(
        TicketClassification,
        method="json_schema",
    )

    primary = protect_primary(
        structured_model, client=redis, has_fallback=fallback is not None
    )
    if fallback is not None:
        secondary = fallback.with_structured_output(
            TicketClassification, method="json_schema"
        )
        primary = primary.with_fallbacks(
            [secondary], exceptions_to_handle=TRANSIENT_ERRORS
        )

    return cast(
        Runnable[dict[str, object], TicketClassification],
        classification_prompt | primary,
    )
