import logging
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langsmith import Client, tracing_context

from supportpilot_ai.core.config import get_settings

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


logger = logging.getLogger(__name__)


def build_tracing_client() -> Client | None:
    settings = get_settings()
    if not settings.langsmith_tracing:
        if settings.langsmith_required:
            raise ValueError("Required tracing must be enabled")
        return None
    try:
        key = settings.langsmith_api_key
        if not key or not key.get_secret_value().strip():
            raise ValueError("LANGSMITH_API_KEY is required when tracing is enabled")
        return Client(
            api_key=key.get_secret_value(), hide_inputs=True, hide_outputs=True
        )
    except Exception:
        if settings.langsmith_required:
            raise
        logger.warning("Optional tracing unavailable")
        return None


def close_tracing(client: Client) -> None:
    try:
        client.close()
    except Exception:
        logger.warning("Trace client shutdown failed")


@contextmanager
def trace_run(name: str, client: Client | None = None) -> Iterator[RunnableConfig]:
    settings = get_settings()
    config: RunnableConfig = {
        "run_name": name,
        "metadata": {
            "request_id": request_id.get() or str(uuid4()),
            "tenant_id": settings.tenant_id,
            "environment": settings.app_env,
        },
    }
    stack = ExitStack()
    try:
        try:
            stack.enter_context(
                tracing_context(
                    enabled=client is not None,
                    project_name=settings.langsmith_project,
                    client=client,
                )
            )
        except Exception:
            if settings.langsmith_required:
                raise
            logger.warning("Optional tracing unavailable")
            # Explicitly override automatic tracing from the process environment.
            stack.enter_context(tracing_context(enabled=False))
        yield config
    finally:
        try:
            stack.close()
        except Exception:
            logger.warning("Trace cleanup failed")
