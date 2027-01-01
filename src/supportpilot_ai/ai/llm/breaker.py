import asyncio
import logging
from collections.abc import Awaitable
from contextvars import ContextVar
from math import ceil
from typing import cast
from uuid import uuid4

from langchain_core.exceptions import ModelConnectionError, ModelTimeoutError
from langchain_core.runnables import Runnable, RunnableConfig, RunnableLambda
from redis.asyncio import Redis
from redis.exceptions import RedisError

from supportpilot_ai.ai.llm.budget import primary_seconds, remaining
from supportpilot_ai.ai.llm.resilience import TRANSIENT_ERRORS, with_retry
from supportpilot_ai.core import get_settings

logger = logging.getLogger(__name__)

# One key per environment, operation and model. Redis time avoids clock skew.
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


def protect_primary[Input, Output](
    model: Runnable[Input, Output],
    *,
    operation: str,
    has_fallback: bool = False,
    client: Redis | None = None,
) -> Runnable[Input, Output]:
    primary_end: ContextVar[float] = ContextVar("primary_end")
    per_call = (
        min(get_settings().llm_provider_timeout_seconds, 8.0)
        if has_fallback
        else get_settings().llm_provider_timeout_seconds
    )

    async def bounded(payload: Input, config: RunnableConfig) -> Output:
        # Recheck after jitter in case scheduling consumed the remaining budget.
        if primary_end.get() - asyncio.get_running_loop().time() < per_call:
            raise ModelTimeoutError("Insufficient primary budget")
        try:
            async with asyncio.timeout(per_call):
                return await model.ainvoke(payload, config)
        except TimeoutError as exc:
            raise ModelTimeoutError("Provider attempt timed out") from exc

    retrying = with_retry(RunnableLambda(bounded))

    async def attempt(
        target: Runnable[Input, Output], payload: Input, config: RunnableConfig
    ) -> Output:
        budget = primary_seconds(has_fallback)
        if budget <= 0:
            raise ModelTimeoutError("No primary budget")
        if budget < 2 * per_call + 0.75:
            target = model
        end = asyncio.get_running_loop().time() + budget
        scope = primary_end.set(end)
        try:
            async with asyncio.timeout_at(end):
                return await target.ainvoke(payload, config)
        except TimeoutError as exc:
            raise ModelTimeoutError("Primary deadline reached") from exc
        finally:
            primary_end.reset(scope)

    async def invoke(payload: Input, config: RunnableConfig) -> Output:
        if client is None:
            return await attempt(retrying, payload, config)
        settings = get_settings()
        key = f"supportpilot:{settings.app_env}:{operation}:{settings.llm_model}"
        lease = ceil(settings.llm_timeout_seconds) + 1
        cooldown = settings.llm_cooldown_seconds
        ttl = max(lease, cooldown) + 3600
        try:
            async with asyncio.timeout(min(0.5, remaining() * 0.15)):
                token = await cast(
                    Awaitable[str], client.eval(_ADMIT, 1, key, uuid4().hex, lease, ttl)
                )
        except (RedisError, TimeoutError) as exc:
            raise CircuitOpen("Breaker state unavailable") from exc
        if not token:
            raise CircuitOpen("Primary model is cooling down")

        async def record(outcome: str) -> None:
            try:
                async with asyncio.timeout(min(0.1, remaining() * 0.5)):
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
            except (RedisError, TimeoutError):
                logger.warning("Could not update model circuit state")

        # A recovery probe makes exactly one provider call.
        target = model if token.startswith("probe:") else retrying
        try:
            result = await attempt(target, payload, config)
        except TRANSIENT_ERRORS:
            await record("failed")
            raise
        await record("ok")
        return result

    return RunnableLambda(invoke, name="protected_primary")
