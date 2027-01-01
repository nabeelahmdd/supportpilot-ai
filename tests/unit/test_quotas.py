from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from supportpilot_ai.modules.quotas import (
    BillingPeriod,
    QuotaDecision,
    QuotaDenial,
    Subscription,
    TokenPlan,
    TokenUsage,
    evaluate_quota,
)

START = datetime(2027, 1, 15, tzinfo=UTC)
END = datetime(2027, 2, 15, tzinfo=UTC)
PERIOD = BillingPeriod(start=START, end=END)
NEXT = BillingPeriod(start=END, end=datetime(2027, 3, 15, tzinfo=UTC))


def subscription(tenant="a", limit=100, active=True, period=PERIOD):
    return Subscription(
        tenant_id=tenant,
        plan=TokenPlan(plan_id="test", monthly_tokens=limit),
        active=active,
        period=period,
    )


def usage(tenant="a", consumed=65, reserved=15, period=PERIOD):
    return TokenUsage(
        tenant_id=tenant, period=period, consumed=consumed, reserved=reserved
    )


def check(**overrides):
    params = dict(
        tenant_id="a",
        subscription=subscription(),
        usage=usage(),
        requested_tokens=20,
        now=START,
    )
    return evaluate_quota(**(params | overrides))


def test_exact_limit_and_outstanding_reservations():
    decision = check()
    assert decision.allowed and decision.available == 20
    assert check(requested_tokens=21) == QuotaDecision(20, QuotaDenial.LIMIT_EXCEEDED)
    assert check(usage=usage(reserved=0), requested_tokens=35).allowed


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"subscription": None}, QuotaDenial.NO_SUBSCRIPTION),
        ({"subscription": subscription(active=False)}, QuotaDenial.INACTIVE),
        ({"subscription": subscription(tenant="b")}, QuotaDenial.TENANT_MISMATCH),
        ({"usage": usage(tenant="b")}, QuotaDenial.TENANT_MISMATCH),
        ({"usage": None}, QuotaDenial.USAGE_UNAVAILABLE),
        ({"usage": usage(period=NEXT)}, QuotaDenial.PERIOD_MISMATCH),
        ({"now": START - timedelta(microseconds=1)}, QuotaDenial.OUTSIDE_PERIOD),
        ({"now": END}, QuotaDenial.OUTSIDE_PERIOD),
        ({"subscription": subscription(limit=0)}, QuotaDenial.LIMIT_EXCEEDED),
        ({"subscription": subscription(limit=60)}, QuotaDenial.LIMIT_EXCEEDED),
    ],
)
def test_denials_return_no_spendable_balance(changes, reason):
    decision = check(**changes)
    assert not decision.allowed
    assert decision == QuotaDecision(0, reason)


def test_renewal_requires_current_usage():
    current = subscription(period=NEXT)
    assert check(now=END, subscription=current).denial == QuotaDenial.PERIOD_MISMATCH
    fresh = usage(period=NEXT, consumed=0, reserved=0)
    assert check(now=END, subscription=current, usage=fresh) == QuotaDecision(100)


def test_equal_instants_in_different_time_zones_match():
    zone = timezone(timedelta(hours=5, minutes=30))
    local = BillingPeriod(start=START.astimezone(zone), end=END.astimezone(zone))
    assert check(usage=usage(period=local), now=local.start).allowed


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "10"])
def test_invalid_requests(value):
    with pytest.raises(ValidationError):
        check(requested_tokens=value)


@pytest.mark.parametrize(
    "build",
    [
        lambda: usage(reserved=-1),
        lambda: usage(consumed=-1),
        lambda: subscription(limit=-1),
        lambda: subscription(tenant=" "),
        lambda: BillingPeriod(start=END, end=START),
        lambda: BillingPeriod(start=START, end=START),
        lambda: check(now=START.replace(tzinfo=None)),
    ],
)
def test_invalid_records(build):
    with pytest.raises(ValidationError):
        build()
