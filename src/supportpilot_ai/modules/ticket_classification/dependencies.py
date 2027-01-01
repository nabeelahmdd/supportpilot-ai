from langchain_core.runnables import Runnable

from supportpilot_ai.core.resources import WorkerResource
from supportpilot_ai.modules.llm import get_fallback_model, get_model
from supportpilot_ai.modules.ticket_classification.chain import (
    build_classification_chain,
)
from supportpilot_ai.modules.ticket_classification.schemas import (
    TicketClassification,
)


@WorkerResource
def get_classification_chain() -> Runnable[
    dict[str, object],
    TicketClassification,
]:
    return build_classification_chain(get_model(), get_fallback_model())
