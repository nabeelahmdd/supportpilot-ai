import asyncio

from langchain_core.runnables import Runnable

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm.exceptions import LLMTimeoutError
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)


async def classify_ticket(
    query: str,
    chain: Runnable[dict[str, object], TicketClassification],
) -> TicketClassification:
    settings = get_settings()

    try:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            return await chain.ainvoke(
                {
                    "company_name": "SupportPilot",
                    "query": query,
                }
            )
    except TimeoutError as exc:
        raise LLMTimeoutError() from exc
