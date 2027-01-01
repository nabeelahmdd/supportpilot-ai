from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from supportpilot_ai.ai.llm.exceptions import LLMConfigurationError
from supportpilot_ai.ai.llm.factory import build_fallback_model, build_primary_model
from supportpilot_ai.core.config import get_settings
from supportpilot_ai.main import create_app

OPENAI = "openai:gpt-4.1-mini"
GEMINI = "google_genai:gemini-3.1-flash-lite"


@pytest.fixture(autouse=True)
def deployment(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("offline-openai"))
    monkeypatch.setattr(settings, "google_api_key", SecretStr("offline-google"))
    monkeypatch.setattr(settings, "llm_provider_timeout_seconds", 7)
    monkeypatch.setattr(settings, "ai_required", True)
    return settings


@pytest.mark.parametrize("primary,secondary", [(OPENAI, GEMINI), (GEMINI, OPENAI)])
def test_provider_order_and_runtime(deployment, primary, secondary):
    deployment.llm_model = primary
    deployment.llm_max_output_tokens = 512
    deployment.llm_fallback_model = secondary
    models = []

    def capture(factory):
        model = factory()
        models.append(model)
        return model

    with (
        patch(
            "supportpilot_ai.ai.llm.lifecycle.build_primary_model",
            side_effect=lambda: capture(build_primary_model),
        ),
        patch(
            "supportpilot_ai.ai.llm.lifecycle.build_fallback_model",
            side_effect=lambda: capture(build_fallback_model),
        ),
        TestClient(create_app()) as api,
    ):
        assert api.app.state.runtime.ai.fallback is not None
        first, second = models
    google, openai = (first, second) if primary == GEMINI else (second, first)
    assert google.google_api_key.get_secret_value() == "offline-google"
    assert google.max_retries == 1
    assert google.timeout == 7
    assert google.max_output_tokens == 512
    assert openai.max_tokens == 512
    assert openai.openai_api_key.get_secret_value() == "offline-openai"
    assert openai.root_async_client.max_retries == 0
    assert openai.request_timeout == 7


@pytest.mark.parametrize("name", ["invalid", "unknown:m", "openai:", "google_genai: "])
def test_reject_invalid_provider_config(deployment, name):
    deployment.llm_model = name
    with pytest.raises(LLMConfigurationError):
        with TestClient(create_app()):
            pytest.fail("Invalid provider accepted")


@pytest.mark.parametrize(
    "provider,secret", [(OPENAI, "openai_api_key"), (GEMINI, "google_api_key")]
)
def test_only_configured_providers_need_keys(deployment, provider, secret):
    setattr(deployment, secret, SecretStr("  "))
    deployment.llm_model = GEMINI if provider == OPENAI else OPENAI
    deployment.llm_fallback_model = ""
    with TestClient(create_app()) as api:
        assert api.app.state.runtime.ai.fallback is None
    deployment.llm_fallback_model = provider
    with pytest.raises(LLMConfigurationError):
        with TestClient(create_app()):
            pytest.fail("Invalid fallback accepted")


def test_duplicate_model_is_rejected(deployment):
    deployment.llm_model = OPENAI
    deployment.llm_fallback_model = OPENAI
    with pytest.raises(LLMConfigurationError):
        with TestClient(create_app()):
            pytest.fail("Invalid fallback accepted")


@pytest.mark.parametrize("primary", [OPENAI, GEMINI])
def test_cross_provider_recovery(primary, deployment, monkeypatch):
    deployment.llm_model = primary
    deployment.llm_max_output_tokens = 512
    deployment.llm_fallback_model = GEMINI if primary == OPENAI else OPENAI
    calls = install_transports(monkeypatch, fail=primary)
    response = classify()
    assert response.json() == {"category": "order"}
    assert calls == [primary, primary, deployment.llm_fallback_model]


@pytest.mark.parametrize("reply", ['{"category":"other"}', "bad JSON"])
def test_openai_invalid_output_escalates_without_replay(
    deployment, monkeypatch, caplog, reply
):
    deployment.llm_model = OPENAI
    deployment.llm_fallback_model = GEMINI
    calls = install_transports(monkeypatch, reply=reply)
    assert classify().json() == {"category": "escalation"}
    assert "classification_invalid_output" in caplog.text
    assert calls == [OPENAI]


def classify():
    from fastapi.testclient import TestClient

    from supportpilot_ai.main import create_app

    with TestClient(create_app()) as client:
        return client.post("/api/v1/tickets/classify", json={"query": "Order status?"})


def install_transports(monkeypatch, *, fail=None, reply='{"category":"order"}'):
    from google.genai import types
    from google.genai.errors import ServerError
    from google.genai.models import AsyncModels
    from httpx import Response

    calls = []

    async def google_send(self, **kwargs):
        assert (
            kwargs["config"].max_output_tokens == get_settings().llm_max_output_tokens
        )
        calls.append(GEMINI)
        if fail == GEMINI:
            raise ServerError(503, {"error": {"message": "offline", "code": 503}})
        content = types.Content(role="model", parts=[types.Part(text=reply)])
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=content, finish_reason="STOP")]
        )

    async def openai_send(request, **kwargs):
        import json

        assert (
            json.loads(request.content)["max_completion_tokens"]
            == get_settings().llm_max_output_tokens
        )
        calls.append(OPENAI)
        if fail == OPENAI:
            return Response(
                503, json={"error": {"message": "offline"}}, request=request
            )
        return Response(
            200,
            request=request,
            json={
                "id": "chatcmpl-offline",
                "created": 1,
                "model": "gpt-4.1-mini",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": reply},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    monkeypatch.setattr(AsyncModels, "generate_content", google_send)
    from supportpilot_ai.ai.llm import factory as model_module

    build = model_module._build_model

    def offline_model(name):
        model = build(name)
        if name == OPENAI:
            monkeypatch.setattr(model.root_async_client._client, "send", openai_send)
        return model

    monkeypatch.setattr(model_module, "_build_model", offline_model)
    return calls
