import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from redis.asyncio import Redis

from supportpilot_ai.modules.quotas import (
    BillingPeriod,
    Subscription,
    TokenPlan,
    TokenReservations,
    TokenUsage,
)
from supportpilot_ai.modules.quotas import (
    ReservationResult as Result,
)


@pytest.fixture
def ledger(monkeypatch):
    from supportpilot_ai.core import get_settings

    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL for quota integration tests")
    env = uuid4().hex
    monkeypatch.setattr(get_settings(), "app_env", env)
    now = datetime.now(UTC)
    period = BillingPeriod(start=now - timedelta(days=1), end=now + timedelta(days=28))

    async def run(test):
        async with Redis.from_url(url, decode_responses=True) as redis:

            def account(tenant="a", active=True, period=period, client=redis):
                subscription = Subscription(
                    tenant_id=tenant,
                    active=active,
                    period=period,
                    plan=TokenPlan(plan_id="test", monthly_tokens=100),
                )
                return TokenReservations(
                    client, tenant_id=tenant, subscription=subscription
                )

            def opening(tenant="a", consumed=0, reserved=0):
                return TokenUsage(
                    tenant_id=tenant,
                    period=period,
                    consumed=consumed,
                    reserved=reserved,
                )

            try:
                await test(account, opening, redis)
            finally:
                keys = [
                    k
                    async for k in redis.scan_iter(match=f"supportpilot:{env}:tokens:*")
                ]
                if keys:
                    await redis.delete(*keys)

    return lambda test: asyncio.run(run(test))


def test_workers_cannot_overspend(ledger):
    async def scenario(account, opening, redis):
        first = account()
        assert await first.initialize(opening(consumed=10)) == Result.INITIALIZED
        async with Redis.from_url(os.environ["TEST_REDIS_URL"]) as other:
            workers = [first, account(client=other)]
            results = await asyncio.gather(
                *(workers[i % 2].reserve(str(i), 10) for i in range(40))
            )
            assert results.count(Result.RESERVED) == 9
            assert results.count(Result.EXHAUSTED) == 31
        assert await first.initialize(opening()) == Result.EXISTS
        assert await first.reserve("extra", 1) == Result.EXHAUSTED
        assert await redis.ttl(first._key) > 0

    ledger(scenario)


def test_duplicate_attempts_and_settlement(ledger):
    async def scenario(account, opening, redis):
        a = account()
        await a.initialize(opening())
        results = await asyncio.gather(*(a.reserve("id", 80) for _ in range(12)))
        assert results.count(Result.RESERVED) == 1
        assert results.count(Result.DUPLICATE) == 11
        assert await a.reserve("id", 30) == Result.CONFLICT
        results = await asyncio.gather(*(a.settle("id", 35) for _ in range(12)))
        assert results.count(Result.SETTLED) == 1
        assert results.count(Result.DUPLICATE) == 11
        assert await a.settle("id", 40) == Result.CONFLICT
        assert await a.release("id") == Result.CONFLICT
        assert await a.reserve("id", 80) == Result.DUPLICATE
        assert await a.reserve("too-big", 66) == Result.EXHAUSTED
        assert await a.reserve("fits", 65) == Result.RESERVED

    ledger(scenario)


def test_release_recovery_and_overage(ledger):
    async def scenario(account, opening, redis):
        a = account()
        await a.initialize(opening())
        await a.reserve("failed", 100)
        assert await account().release("failed") == Result.RELEASED
        assert await a.release("failed") == Result.DUPLICATE
        assert await a.settle("failed", 1) == Result.CONFLICT
        assert await a.reserve("late", 100) == Result.RESERVED
        assert await account(active=False).settle("late", 105) == Result.SETTLED
        assert await redis.hmget(a._key, "consumed", "reserved") == ["105", "0"]
        assert await a.reserve("another", 1) == Result.EXHAUSTED

    ledger(scenario)


def test_scope_and_missing_state(ledger):
    async def scenario(account, opening, redis):
        a, b = account(), account("b")
        assert await a.reserve("id", 1) == Result.UNAVAILABLE
        assert await account(active=False).reserve("id", 1) == Result.INACTIVE
        for invalid in (opening("b"), opening(reserved=1)):
            with pytest.raises(ValueError):
                await a.initialize(invalid)
        await a.initialize(opening())
        await b.initialize(opening("b"))
        assert await a.reserve("id", 100) == Result.RESERVED
        assert await b.settle("id", 10) == Result.MISSING
        assert await b.reserve("id", 100) == Result.RESERVED
        old = opening().period
        previous = BillingPeriod(start=old.start - timedelta(days=30), end=old.start)
        assert await account(period=previous).settle("id", 1) == Result.UNAVAILABLE
        assert (
            await account(period=previous).initialize(
                TokenUsage(tenant_id="a", period=previous, consumed=0, reserved=0)
            )
            == Result.OUTSIDE_PERIOD
        )
        for invalid in (0, -1, True, 2**53, 1.5):
            with pytest.raises(ValueError):
                await a.reserve("bad", invalid)
        with pytest.raises(ValueError):
            await a.settle("id", -1)
        await redis.delete(a._key)
        assert await a.reserve("new", 1) == Result.UNAVAILABLE

    ledger(scenario)


def test_competing_finalizations(ledger):
    async def scenario(account, opening, redis):
        a = account()
        await a.initialize(opening())
        await a.reserve("id", 50)
        results = await asyncio.gather(a.release("id"), a.settle("id", 30))
        assert results.count(Result.CONFLICT) == 1
        expected = "30" if Result.SETTLED in results else "0"
        assert await redis.hmget(a._key, "consumed", "reserved") == [expected, "0"]

    ledger(scenario)
