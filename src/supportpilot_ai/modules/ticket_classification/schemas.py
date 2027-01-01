from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TicketClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "order",
        "policy",
        "escalation",
    ] = Field(description="Primary category of the customer query.")


class TicketClassificationRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    query: str = Field(
        min_length=1,
        max_length=5000,
    )
