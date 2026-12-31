from langchain_core.runnables import Runnable

from supportpilot_ai.modules.llm import execute_chain
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)


async def classify_ticket(
    query: str,
    chain: Runnable[dict[str, object], TicketClassification],
) -> TicketClassification:
    payload: dict[str, object] = {
        "company_name": "SupportPilot",
        "query": query,
    }

    return await execute_chain(
        chain=chain,
        payload=payload,
        run_name="ticket_classification",
    )
