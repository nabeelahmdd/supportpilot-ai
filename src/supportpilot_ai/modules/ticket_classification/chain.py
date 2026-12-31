from typing import cast

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.llm.resilience import with_retry
from supportpilot_ai.modules.ticket_classification.prompts import (
    classification_prompt,
)
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)


def build_classification_chain(
    model: BaseChatModel,
) -> Runnable[dict[str, object], TicketClassification]:
    structured_model = model.with_structured_output(
        TicketClassification,
        method="json_schema",
    )

    return cast(
        Runnable[dict[str, object], TicketClassification],
        classification_prompt | with_retry(structured_model),
    )
