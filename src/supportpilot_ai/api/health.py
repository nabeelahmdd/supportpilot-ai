import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request

from supportpilot_ai.core.database import ping_database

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
    return {"status": "ready"}
