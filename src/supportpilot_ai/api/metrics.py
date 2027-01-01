from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from supportpilot_ai.infrastructure.observability.metrics import registry


def stream_metrics() -> Response:
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
