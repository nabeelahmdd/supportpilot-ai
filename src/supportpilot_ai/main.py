from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from anyio import CapacityLimiter
from fastapi import FastAPI

from supportpilot_ai.api.exception_handlers import (
    application_exception_handler,
)
from supportpilot_ai.api.health import router as health_router
from supportpilot_ai.api.metrics import stream_metrics
from supportpilot_ai.api.transport import RequestTransport
from supportpilot_ai.api.v1 import api_router
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.core.database import build_engine
from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.core.redis import close_redis
from supportpilot_ai.core.tracing import close_tracing, prepare_tracing
from supportpilot_ai.runtime import close_ai, prepare_ai


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with AsyncExitStack() as stack:
        stack.push_async_callback(close_redis)
        stack.callback(close_tracing)
        prepare_tracing()
        stack.push_async_callback(close_ai)
        app.state.engine = engine = build_engine()
        stack.push_async_callback(engine.dispose)
        app.state.ai_prepared = prepare_ai()
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="SupportPilot AI", version="0.0.1", lifespan=lifespan)

    app.state.classification_slots = CapacityLimiter(
        get_settings().classification_worker_limit
    )
    app.state.stream_slots = CapacityLimiter(get_settings().stream_worker_limit)
    app.add_middleware(RequestTransport)

    app.add_exception_handler(
        ApplicationError,
        application_exception_handler,
    )

    if get_settings().stream_metrics_enabled:
        app.add_api_route("/metrics", stream_metrics, include_in_schema=False)

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(api_router)
    return app


app = create_app()
