import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from math import ceil
from typing import cast
from uuid import uuid4

from anyio import CapacityLimiter, WouldBlock
from redis.exceptions import RedisError

from supportpilot_ai.core import stream_metrics as metrics
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.exceptions import ApplicationError, ErrorCode
from supportpilot_ai.core.redis import get_redis

logger = logging.getLogger(__name__)

# A sorted set stores one unique owner per stream. Redis time avoids client skew.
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


class StreamCapacityError(ApplicationError):
    code = ErrorCode.STREAM_CAPACITY
    message = "Chat capacity is temporarily unavailable."


class StreamExpired(Exception):
    """The stream must stop before its Redis lease can be reassigned."""


@asynccontextmanager
async def _shared_slot() -> AsyncIterator[None]:
    settings = get_settings()
    limit = settings.stream_global_limit
    if not limit:
        yield
        return
    client = get_redis()
    if client is None:
        metrics.rejections.labels("redis").inc()
        raise StreamCapacityError()
    key = f"supportpilot:{settings.app_env}:chat:leases"
    owner = uuid4().hex
    lifetime = settings.llm_timeout_seconds + settings.stream_send_seconds
    deadline = asyncio.get_running_loop().time() + lifetime
    ttl_ms = ceil((lifetime + 2) * 1000)
    try:
        async with asyncio.timeout(min(1.0, lifetime)):
            admitted = await cast(
                Awaitable[int], client.eval(_CLAIM, 1, key, limit, ttl_ms, owner)
            )
    except (RedisError, TimeoutError) as exc:
        metrics.rejections.labels("redis").inc()
        raise StreamCapacityError() from exc
    if not admitted:
        metrics.rejections.labels("global").inc()
        raise StreamCapacityError()

    budget = asyncio.timeout_at(deadline)
    try:
        async with budget:
            yield
    except TimeoutError as exc:
        if budget.expired():
            raise StreamExpired() from exc
        raise
    finally:
        try:
            async with asyncio.timeout(0.5):
                await cast(Awaitable[int], client.zrem(key, owner))
        except (RedisError, TimeoutError):
            logger.warning("Stream lease release failed, awaiting expiry")


@asynccontextmanager
async def stream_slot(slots: CapacityLimiter) -> AsyncIterator[None]:
    try:
        slots.acquire_nowait()
    except WouldBlock as exc:
        metrics.rejections.labels("worker").inc()
        raise StreamCapacityError() from exc
    try:
        async with _shared_slot():
            yield
    finally:
        slots.release()
