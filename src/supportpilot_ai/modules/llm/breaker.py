import logging
from collections.abc import Awaitable
from functools import lru_cache
from math import ceil
from typing import cast
from uuid import uuid4

from langchain_core.exceptions import ModelConnectionError
from langchain_core.runnables import Runnable, RunnableConfig, RunnableLambda
from redis.asyncio import Redis
from redis.exceptions import RedisError

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm.resilience import TRANSIENT_ERRORS, with_retry

logger = logging.getLogger(__name__)

# One key per environment and model. Redis time avoids clock skew across workers.
# A new generation invalidates late results from calls started before opening.
_ADMIT = """
redis.replicate_commands()
local key = KEYS[1]
local until_at = redis.call('HGET', key, 'until')
if not until_at then
    redis.call('HSETNX', key, 'generation', ARGV[1])
    redis.call('EXPIRE', key, ARGV[3])
    return redis.call('HGET', key, 'generation')
end
local now = tonumber(redis.call('TIME')[1])
if now < tonumber(until_at) then return '' end
local probe = 'probe:' .. ARGV[1]
redis.call('HSET', key, 'generation', probe, 'until', now + tonumber(ARGV[2]))
redis.call('EXPIRE', key, ARGV[3])
return probe
"""

_RECORD = """
redis.replicate_commands()
local key = KEYS[1]
if redis.call('HGET', key, 'generation') ~= ARGV[1] then return 0 end
if ARGV[2] == 'ok' then
    if redis.call('HEXISTS', key, 'until') == 1 then
        redis.call('DEL', key)
    else
        redis.call('HDEL', key, 'failures')
    end
elseif redis.call('HINCRBY', key, 'failures', 1) >= tonumber(ARGV[3])
    or redis.call('HEXISTS', key, 'until') == 1 then
    local now = tonumber(redis.call('TIME')[1])
    redis.call('HSET', key, 'generation', 'open', 'until', now + tonumber(ARGV[4]))
    redis.call('EXPIRE', key, ARGV[5])
end
return 1
"""


class CircuitOpen(ModelConnectionError):
    """Skip primary attempts and let LangChain select the configured fallback."""


@lru_cache(maxsize=1)
def get_redis() -> Redis | None:
    url = get_settings().redis_url
    if not url or not url.get_secret_value():
        return None
    return Redis.from_url(
        url.get_secret_value(),
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
    )


async def close_redis() -> None:
    if get_redis.cache_info().currsize:
        client = get_redis()
        if client is not None:
            await client.aclose()
        get_redis.cache_clear()


def protect_primary[Input, Output](
    model: Runnable[Input, Output],
) -> Runnable[Input, Output]:
    retrying = with_retry(model)

    async def invoke(payload: Input, config: RunnableConfig) -> Output:
        client = get_redis()
        if client is None:
            return await retrying.ainvoke(payload, config)
        settings = get_settings()
        key = f"supportpilot:{settings.app_env}:classification:{settings.llm_model}"
        lease = ceil(settings.llm_timeout_seconds) + 1
        cooldown = settings.llm_cooldown_seconds
        ttl = max(lease, cooldown) + 3600
        try:
            token = await cast(
                Awaitable[str], client.eval(_ADMIT, 1, key, uuid4().hex, lease, ttl)
            )
        except RedisError as exc:
            raise CircuitOpen("Breaker state unavailable") from exc
        if not token:
            raise CircuitOpen("Primary model is cooling down")

        async def record(outcome: str) -> None:
            try:
                await cast(
                    Awaitable[str],
                    client.eval(
                        _RECORD,
                        1,
                        key,
                        token,
                        outcome,
                        settings.llm_failure_threshold,
                        cooldown,
                        ttl,
                    ),
                )
            except RedisError:
                logger.warning("Could not update model circuit state")

        # A recovery probe makes exactly one provider call.
        target = model if token.startswith("probe:") else retrying
        try:
            result = await target.ainvoke(payload, config)
        except TRANSIENT_ERRORS:
            await record("failed")
            raise
        await record("ok")
        return result

    return RunnableLambda(invoke, name="protected_primary")
