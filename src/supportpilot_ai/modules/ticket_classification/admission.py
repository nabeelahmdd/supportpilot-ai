from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from anyio import CapacityLimiter
from redis.asyncio import Redis

from supportpilot_ai.ai.llm import LLMTimeoutError
from supportpilot_ai.core import ApplicationError, ErrorCode, get_settings
from supportpilot_ai.infrastructure import (
    CapacityExceeded,
    LeaseExpired,
    admission_slot,
)


class ClassificationCapacityError(ApplicationError):
    code = ErrorCode.CLASSIFICATION_CAPACITY
    message = "Classification capacity is temporarily unavailable."


@dataclass(frozen=True, slots=True)
class ClassificationCapacity:
    slots: CapacityLimiter
    redis: Redis | None


@asynccontextmanager
async def classification_slot(
    slots: CapacityLimiter, redis: Redis | None
) -> AsyncIterator[None]:
    settings = get_settings()
    try:
        async with admission_slot(
            slots,
            "classification",
            settings.classification_global_limit,
            settings.llm_timeout_seconds + 1,
            redis,
        ):
            yield
    except CapacityExceeded as exc:
        raise ClassificationCapacityError() from exc
    except LeaseExpired as exc:
        raise LLMTimeoutError() from exc
