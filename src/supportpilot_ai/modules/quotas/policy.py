"""Read-only quota decisions. Concurrent writers must reserve atomically."""

from dataclasses import dataclass
from datetime import UTC
from enum import StrEnum

from pydantic import AwareDatetime, ConfigDict, PositiveInt, validate_call

from supportpilot_ai.modules.quotas.schemas import Identifier, Subscription, TokenUsage


class QuotaDenial(StrEnum):
    NO_SUBSCRIPTION = "no_subscription"
    TENANT_MISMATCH = "tenant_mismatch"
    INACTIVE = "inactive"
    OUTSIDE_PERIOD = "outside_period"
    USAGE_UNAVAILABLE = "usage_unavailable"
    PERIOD_MISMATCH = "period_mismatch"
    LIMIT_EXCEEDED = "limit_exceeded"


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    """Available tokens before the proposed reservation."""

    available: int
    denial: QuotaDenial | None = None

    @property
    def allowed(self) -> bool:
        return self.denial is None


@validate_call(config=ConfigDict(strict=True))
def evaluate_quota(
    *,
    tenant_id: Identifier,
    subscription: Subscription | None,
    usage: TokenUsage | None,
    requested_tokens: PositiveInt,
    now: AwareDatetime,
) -> QuotaDecision:
    """Evaluate one tenant's current monthly entitlement at a trusted instant."""
    if subscription is None:
        return QuotaDecision(0, QuotaDenial.NO_SUBSCRIPTION)
    if subscription.tenant_id != tenant_id:
        return QuotaDecision(0, QuotaDenial.TENANT_MISMATCH)
    if not subscription.active:
        return QuotaDecision(0, QuotaDenial.INACTIVE)
    period = subscription.period
    if not period.start <= now.astimezone(UTC) < period.end:
        return QuotaDecision(0, QuotaDenial.OUTSIDE_PERIOD)
    if usage is None:
        return QuotaDecision(0, QuotaDenial.USAGE_UNAVAILABLE)
    if usage.tenant_id != tenant_id:
        return QuotaDecision(0, QuotaDenial.TENANT_MISMATCH)
    if usage.period != period:
        return QuotaDecision(0, QuotaDenial.PERIOD_MISMATCH)

    available = max(
        0, subscription.plan.monthly_tokens - usage.consumed - usage.reserved
    )
    if requested_tokens > available:
        return QuotaDecision(available, QuotaDenial.LIMIT_EXCEEDED)
    return QuotaDecision(available)
