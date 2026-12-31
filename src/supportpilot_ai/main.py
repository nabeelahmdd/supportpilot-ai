from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import CapacityLimiter
from fastapi import FastAPI

from supportpilot_ai.api.exception_handlers import (
    application_exception_handler,
)
from supportpilot_ai.api.health import router as health_router
from supportpilot_ai.api.transport import RequestTransport
from supportpilot_ai.api.v1 import api_router
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.database import build_engine
from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.modules.llm.breaker import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = build_engine()
    app.state.engine = engine
    try:
        yield
    finally:
        await engine.dispose()
        await close_redis()


def create_app() -> FastAPI:
    app = FastAPI(title="SupportPilot AI", version="0.0.1", lifespan=lifespan)

    app.state.stream_slots = CapacityLimiter(get_settings().stream_worker_limit)
    app.add_middleware(RequestTransport)

    app.add_exception_handler(
        ApplicationError,
        application_exception_handler,
    )

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(api_router)
    return app


app = create_app()
