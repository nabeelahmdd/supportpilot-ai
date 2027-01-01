from typing import Annotated

from fastapi import APIRouter, Depends
from langchain_core.runnables import Runnable

from supportpilot_ai.api.dependencies import RuntimeDependency, get_classification_chain
from supportpilot_ai.modules.ticket_classification import (
    TicketClassification,
    TicketClassificationRequest,
    classify_ticket,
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
    chain: ClassificationChain,
    runtime: RuntimeDependency,
) -> TicketClassification:
    return await classify_ticket(
        query=payload.query,
        chain=chain,
        capacity=runtime.classification_capacity,
        tracing=runtime.tracing,
    )
