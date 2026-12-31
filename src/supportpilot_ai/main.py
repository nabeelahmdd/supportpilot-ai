from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response

from supportpilot_ai.api.exception_handlers import (
    application_exception_handler,
)
from supportpilot_ai.api.health import router as health_router
from supportpilot_ai.api.v1 import api_router
from supportpilot_ai.core.database import build_engine
from supportpilot_ai.core.exceptions import ApplicationError
from supportpilot_ai.core.tracing import request_id as current_request_id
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

    @app.middleware("http")
    async def request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = str(uuid4())
        token = current_request_id.set(request.state.request_id)
        try:
            response = await call_next(request)
        finally:
            current_request_id.reset(token)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    app.add_exception_handler(
        ApplicationError,
        application_exception_handler,
    )

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(api_router)
    return app


app = create_app()
