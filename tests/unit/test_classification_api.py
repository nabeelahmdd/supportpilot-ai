import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from google.genai import types
from google.genai.models import AsyncModels
from langchain_core.exceptions import (
    ModelAuthenticationError,
    ModelInvalidRequestError,
    ModelNotFoundError,
    ModelPermissionDeniedError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
)
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app
from supportpilot_ai.modules.llm import get_fallback_model, get_model
from supportpilot_ai.modules.ticket_classification import get_classification_chain

PATH = "/api/v1/tickets/classify"
CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures/ticket_routes.json").read_text()
)


@pytest.fixture
def offline(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_api_key", SecretStr("offline-test"))
    monkeypatch.setattr(settings, "llm_model", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setattr(settings, "llm_fallback_model", None)
    monkeypatch.setattr(settings, "llm_provider_timeout_seconds", 10)
    for cached in (get_model, get_fallback_model, get_classification_chain):
        cached.cache_clear()
    yield
    for cached in (get_model, get_fallback_model, get_classification_chain):
        cached.cache_clear()


@pytest.mark.parametrize("case", CASES)
def test_classify_through_gemini_adapter(case, offline, monkeypatch, caplog):
    calls = []

    async def generate(self, **kwargs):
        options = kwargs["config"].http_options
        calls.append((options.retry_options.attempts, options.timeout))
        content = types.Content(role="model", parts=[types.Part(text=case["reply"])])
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=content, finish_reason="STOP")]
        )

    monkeypatch.setattr(AsyncModels, "generate_content", generate)
    with TestClient(create_app()) as client:
        response = client.post(PATH, json={"query": case["ticket"]})
    assert response.status_code == 200
    assert response.json() == {"category": case["expected"]}
    assert calls == [(1, 10000)]
    invalid = case.get("invalid_output", False)
    assert ("classification_invalid_output" in caplog.text) == invalid


@pytest.mark.parametrize(
    "body",
    [{}, {"query": "  "}, {"query": "x" * 5001}, {"query": "Hi", "model": "evil"}],
)
def test_invalid_request_never_invokes_model(body):
    app = create_app()
    call = AsyncMock()
    app.dependency_overrides[get_classification_chain] = lambda: RunnableLambda(call)
    with TestClient(app) as client:
        assert client.post(PATH, json=body).status_code == 422
    call.assert_not_awaited()


@pytest.mark.parametrize(
    "error,status,code",
    [
        (ModelRateLimitError("private"), 503, "llm_rate_limit"),
        (ModelTimeoutError("private"), 504, "llm_timeout"),
        (ModelAuthenticationError("private"), 500, "llm_configuration_error"),
        (ModelPermissionDeniedError("private"), 500, "llm_configuration_error"),
        (ModelNotFoundError("private"), 500, "llm_configuration_error"),
        (ModelRefusalError("private"), 422, "llm_refusal"),
        (ModelInvalidRequestError("private"), 502, "llm_invalid_request"),
        (None, 504, "llm_timeout"),
    ],
)
def test_error_contract(error, status, code, monkeypatch):
    async def fail(payload):
        if error:
            raise error
        await asyncio.sleep(5)

    monkeypatch.setattr(get_settings(), "llm_timeout_seconds", 0.1)
    app = create_app()
    app.dependency_overrides[get_classification_chain] = lambda: RunnableLambda(fail)
    with TestClient(app) as client:
        response = client.post(PATH, json={"query": "Where is my order?"})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "private" not in response.text


def test_exhausted_classification_capacity_skips_model(monkeypatch):
    monkeypatch.setattr(get_settings(), "classification_worker_limit", 1)
    app = create_app()
    model = AsyncMock(return_value={"category": "order"})
    app.dependency_overrides[get_classification_chain] = lambda: RunnableLambda(model)
    with TestClient(app) as client:
        slots = app.state.classification_slots
        client.portal.call(slots.acquire_on_behalf_of, "busy")
        try:
            response = client.post(PATH, json={"query": "status?"})
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "classification_capacity"
            model.assert_not_awaited()
        finally:
            client.portal.call(slots.release_on_behalf_of, "busy")
        assert client.post(PATH, json={"query": "status?"}).status_code == 200
