import logging

from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import Runnable

from supportpilot_ai.core.tracing import request_id
from supportpilot_ai.modules.llm import execute_chain
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)

logger = logging.getLogger(__name__)


async def classify_ticket(
    query: str,
    chain: Runnable[dict[str, object], TicketClassification],
) -> TicketClassification:
    payload: dict[str, object] = {
        "company_name": "SupportPilot",
        "query": query,
    }

    try:
        return await execute_chain(
            chain=chain,
            payload=payload,
            run_name="ticket_classification",
        )
    except OutputParserException:
        logger.warning("classification_invalid_output request_id=%s", request_id.get())
        return TicketClassification(category="escalation")
