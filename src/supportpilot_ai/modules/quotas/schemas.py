"""Trusted billing data supplied by the application, never by chat requests."""

from datetime import UTC
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    NonNegativeInt,
    StringConstraints,
    field_validator,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(min_length=1, pattern=r"^\S+$")]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


class BillingPeriod(_Record):
    start: AwareDatetime
    end: AwareDatetime

    @field_validator("start", "end")
    @classmethod
    def normalize(cls, value: AwareDatetime) -> AwareDatetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("Billing period end must follow start")
        return self


class TokenPlan(_Record):
    plan_id: Identifier
    monthly_tokens: NonNegativeInt


class Subscription(_Record):
    tenant_id: Identifier
    plan: TokenPlan
    active: bool
    period: BillingPeriod


class TokenUsage(_Record):
    tenant_id: Identifier
    period: BillingPeriod
    consumed: NonNegativeInt
    reserved: NonNegativeInt
