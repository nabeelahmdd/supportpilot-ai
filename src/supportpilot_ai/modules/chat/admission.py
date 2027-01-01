from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import CapacityLimiter
from redis.asyncio import Redis

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.exceptions import ApplicationError, ErrorCode
from supportpilot_ai.infrastructure.admission import (
    CapacityExceeded,
    admission_slot,
)
from supportpilot_ai.infrastructure.admission import (
    LeaseExpired as StreamExpired,
)
from supportpilot_ai.infrastructure.observability import metrics

__all__ = ["stream_slot", "StreamCapacityError", "StreamExpired"]


class StreamCapacityError(ApplicationError):
    code = ErrorCode.STREAM_CAPACITY
    message = "Chat capacity is temporarily unavailable."


@asynccontextmanager
async def stream_slot(
    slots: CapacityLimiter, redis: Redis | None
) -> AsyncIterator[None]:
    settings = get_settings()
    try:
        async with admission_slot(
            slots,
            "chat",
            settings.stream_global_limit,
            settings.llm_timeout_seconds + settings.stream_send_seconds,
            redis,
        ):
            yield
    except CapacityExceeded as exc:
        metrics.rejections.labels(exc.reason).inc()
        raise StreamCapacityError() from exc
