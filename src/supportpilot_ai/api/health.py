import asyncio
import logging
from collections.abc import Awaitable
from typing import cast

from fastapi import APIRouter, HTTPException, Request

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.database import ping_database
from supportpilot_ai.core.redis import get_redis

logger = logging.getLogger(__name__)
router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    try:
        async with asyncio.timeout(2):
            await ping_database(request.app.state.engine)
    except Exception as exc:
        logger.warning("Database probe failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    settings = get_settings()
    if settings.require_models and not request.app.state.ai_prepared:
        raise HTTPException(status_code=503, detail="AI unavailable")
    if (
        settings.classification_global_limit
        or settings.stream_global_limit
        or (settings.redis_url and not (settings.llm_fallback_model or "").strip())
    ):
        try:
            async with asyncio.timeout(0.5):
                client = get_redis()
                if client is None or not await cast(Awaitable[bool], client.ping()):
                    raise ConnectionError
        except Exception as exc:
            logger.warning("Redis probe failed: %s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Redis unavailable") from None
    return {"status": "ready"}
