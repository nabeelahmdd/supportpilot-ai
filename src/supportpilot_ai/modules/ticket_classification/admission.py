from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import CapacityLimiter
from redis.asyncio import Redis

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.exceptions import ApplicationError, ErrorCode
from supportpilot_ai.infrastructure.admission import (
    CapacityExceeded,
    LeaseExpired,
    admission_slot,
)
from supportpilot_ai.modules.llm.exceptions import LLMTimeoutError


class ClassificationCapacityError(ApplicationError):
    code = ErrorCode.CLASSIFICATION_CAPACITY
    message = "Classification capacity is temporarily unavailable."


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
