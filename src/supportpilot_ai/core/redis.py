from functools import lru_cache

from redis.asyncio import Redis

from supportpilot_ai.core.config import get_settings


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
