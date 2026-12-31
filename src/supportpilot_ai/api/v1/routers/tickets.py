from typing import Annotated

from fastapi import APIRouter, Depends
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.ticket_classification import (
    TicketClassification,
    TicketClassificationRequest,
    get_classification_chain,
)

router = APIRouter(
    prefix="/tickets",
    tags=["Tickets"],
)

ClassificationChain = Annotated[
    Runnable[dict[str, object], TicketClassification],
    Depends(get_classification_chain),
]


@router.post(
    "/classify",
    response_model=TicketClassification,
)
async def classify_ticket(
    payload: TicketClassificationRequest,
    chain: ClassificationChain,
) -> TicketClassification:
    return await chain.ainvoke(
        {
            "company_name": "SupportPilot",
            "query": payload.query,
        }
    )
