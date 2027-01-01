from redis.asyncio import Redis

from supportpilot_ai.core.config import get_settings


def build_redis() -> Redis | None:
    url = get_settings().redis_url
    if not url or not url.get_secret_value():
        return None
    return Redis.from_url(
        url.get_secret_value(),
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
    )
