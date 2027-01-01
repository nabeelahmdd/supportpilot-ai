import logging

from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import Runnable
from langsmith import Client
from pydantic import ValidationError

from supportpilot_ai.ai.llm import execute_chain
from supportpilot_ai.infrastructure.observability import request_id
from supportpilot_ai.modules.ticket_classification.admission import (
    ClassificationCapacity,
    classification_slot,
)
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)

logger = logging.getLogger(__name__)


async def invoke_classification(
    query: str,
    chain: Runnable[dict[str, object], TicketClassification],
    *,
    run_name: str,
    capacity: ClassificationCapacity,
    tracing: Client | None = None,
) -> TicketClassification:
    payload: dict[str, object] = {
        "company_name": "SupportPilot",
        "query": query,
    }

    try:
        async with classification_slot(capacity.slots, capacity.redis):
            return await execute_chain(
                chain=chain,
                payload=payload,
                run_name=run_name,
                tracing=tracing,
            )
    except ValidationError as exc:
        # OpenAI parses the Pydantic response inside its SDK. Preserve unrelated
        # validation errors so configuration or programming errors stay visible.
        if exc.title != TicketClassification.__name__:
            raise
        raise OutputParserException("Invalid ticket classification") from exc


async def classify_ticket(
    query: str,
    chain: Runnable[dict[str, object], TicketClassification],
    *,
    capacity: ClassificationCapacity,
    tracing: Client | None = None,
) -> TicketClassification:
    try:
        return await invoke_classification(
            query,
            chain,
            run_name="ticket_classification",
            capacity=capacity,
            tracing=tracing,
        )
    except OutputParserException:
        logger.warning("classification_invalid_output request_id=%s", request_id.get())
        return TicketClassification(category="escalation")
