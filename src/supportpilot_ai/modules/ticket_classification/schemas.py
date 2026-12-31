from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TicketClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "order",
        "policy",
        "escalation",
    ] = Field(description="Primary category of the customer query.")
