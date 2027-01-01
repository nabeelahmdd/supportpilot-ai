from typing import Annotated

from fastapi import APIRouter, Depends, Request
from langchain_core.runnables import Runnable

from supportpilot_ai.modules.ticket_classification import (
    TicketClassification,
    TicketClassificationRequest,
    classification_slot,
    classify_ticket,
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
async def classify_ticket_endpoint(
    payload: TicketClassificationRequest,
    request: Request,
    chain: ClassificationChain,
) -> TicketClassification:
    async with classification_slot(request.app.state.classification_slots):
        return await classify_ticket(
            query=payload.query,
            chain=chain,
        )
