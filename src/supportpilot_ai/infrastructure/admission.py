import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from math import ceil
from typing import cast
from uuid import uuid4

from anyio import CapacityLimiter, WouldBlock
from redis.asyncio import Redis
from redis.exceptions import RedisError

from supportpilot_ai.core.config import get_settings

logger = logging.getLogger(__name__)

# A sorted set stores one unique owner per operation. Redis time avoids client skew.
_CLAIM = """
redis.replicate_commands()
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then return 0 end
redis.call('ZADD', KEYS[1], now + tonumber(ARGV[2]), ARGV[3])
local last = redis.call('ZREVRANGE', KEYS[1], 0, 0, 'WITHSCORES')
redis.call('PEXPIREAT', KEYS[1], last[2])
return 1
"""


class CapacityExceeded(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class LeaseExpired(Exception):
    """The operation must stop before its Redis lease can be reassigned."""


@asynccontextmanager
async def _shared_slot(
    operation: str, limit: int, lifetime: float, client: Redis | None
) -> AsyncIterator[None]:
    settings = get_settings()

    if not limit:
        yield
        return
    if client is None:
        raise CapacityExceeded("redis")
    key = f"supportpilot:{settings.app_env}:{operation}:leases"
    owner = uuid4().hex

    deadline = asyncio.get_running_loop().time() + lifetime
    ttl_ms = ceil((lifetime + 2) * 1000)
    try:
        async with asyncio.timeout(min(1.0, lifetime)):
            admitted = await cast(
                Awaitable[int], client.eval(_CLAIM, 1, key, limit, ttl_ms, owner)
            )
    except (RedisError, TimeoutError) as exc:
        raise CapacityExceeded("redis") from exc
    if not admitted:
        raise CapacityExceeded("global")

    budget = asyncio.timeout_at(deadline)
    try:
        async with budget:
            yield
    except TimeoutError as exc:
        if budget.expired():
            raise LeaseExpired() from exc
        raise
    finally:
        try:
            async with asyncio.timeout(0.5):
                await cast(Awaitable[int], client.zrem(key, owner))
        except (RedisError, TimeoutError):
            logger.warning("Admission lease release failed, awaiting expiry")


@asynccontextmanager
async def admission_slot(
    slots: CapacityLimiter,
    operation: str,
    limit: int,
    lifetime: float,
    client: Redis | None,
) -> AsyncIterator[None]:
    try:
        slots.acquire_nowait()
    except WouldBlock as exc:
        raise CapacityExceeded("worker") from exc
    try:
        async with _shared_slot(operation, limit, lifetime, client):
            yield
    finally:
        slots.release()
