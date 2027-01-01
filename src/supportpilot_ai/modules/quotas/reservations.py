"""Bind each reservation to a trusted tenant and original billing period."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal
from urllib.parse import quote

from redis.asyncio import Redis

from supportpilot_ai.core import get_settings
from supportpilot_ai.infrastructure import update_token_ledger
from supportpilot_ai.modules.quotas.schemas import Subscription, TokenUsage


class ReservationResult(StrEnum):
    INITIALIZED = "initialized"
    EXISTS = "exists"
    RESERVED = "reserved"
    DUPLICATE = "duplicate"
    SETTLED = "settled"
    RELEASED = "released"
    MISSING = "missing"
    CONFLICT = "conflict"
    UNAVAILABLE = "unavailable"
    INACTIVE = "inactive"
    EXHAUSTED = "exhausted"
    OUTSIDE_PERIOD = "outside_period"


def _micros(value: datetime) -> int:
    return (value - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)


class TokenReservations:
    """Only RESERVED authorizes a new provider attempt. Redis failures propagate."""

    def __init__(self, client: Redis, *, tenant_id: str, subscription: Subscription):
        if tenant_id != subscription.tenant_id:
            raise ValueError("Subscription belongs to another tenant")
        self._client = client
        self._subscription = subscription
        self._start = _micros(subscription.period.start)
        self._end = _micros(subscription.period.end)
        env = quote(get_settings().app_env, safe="")
        tenant = quote(tenant_id, safe="")
        self._key = f"supportpilot:{env}:tokens:{tenant}:{self._start}:{self._end}"

    async def initialize(self, usage: TokenUsage) -> ReservationResult:
        """Explicit trusted provisioning only. Never recreate a lost live ledger."""
        sub = self._subscription
        if (
            usage.tenant_id != sub.tenant_id
            or usage.period != sub.period
            or usage.reserved
        ):
            raise ValueError("Expected matching opening usage without pending holds")
        if not sub.active:
            return ReservationResult.INACTIVE
        return ReservationResult(
            await update_token_ledger(
                self._client,
                self._key,
                "initialize",
                "",
                usage.consumed,
                sub.plan.monthly_tokens,
                self._start,
                self._end,
            )
        )

    async def reserve(
        self, request_id: str, requested_tokens: int
    ) -> ReservationResult:
        if not self._subscription.active:
            return ReservationResult.INACTIVE
        return await self._transition("reserve", request_id, requested_tokens)

    async def settle(self, request_id: str, actual_tokens: int) -> ReservationResult:
        """Account for actual spend, including overages and late completions."""
        return await self._transition("settle", request_id, actual_tokens)

    async def release(self, request_id: str) -> ReservationResult:
        """Release only after confirming the attempt incurred no usage."""
        return await self._transition("release", request_id, 0)

    async def _transition(
        self,
        operation: Literal["reserve", "settle", "release"],
        request_id: str,
        amount: int,
    ) -> ReservationResult:
        if (
            not isinstance(request_id, str)
            or not request_id.strip()
            or len(request_id) > 256
        ):
            raise ValueError("Expected a nonempty request ID of at most 256 characters")
        return ReservationResult(
            await update_token_ledger(
                self._client,
                self._key,
                operation,
                request_id,
                amount,
                self._subscription.plan.monthly_tokens,
                self._start,
                self._end,
            )
        )
