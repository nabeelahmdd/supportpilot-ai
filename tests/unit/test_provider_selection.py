import pytest
from pydantic import SecretStr

from supportpilot_ai.core.config import get_settings
from supportpilot_ai.modules.llm import get_fallback_model, get_model
from supportpilot_ai.modules.llm.exceptions import LLMConfigurationError
from supportpilot_ai.modules.ticket_classification import get_classification_chain

OPENAI = "openai:gpt-4.1-mini"
GEMINI = "google_genai:gemini-3.1-flash-lite"


@pytest.fixture(autouse=True)
def deployment(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("offline-openai"))
    monkeypatch.setattr(settings, "google_api_key", SecretStr("offline-google"))
    monkeypatch.setattr(settings, "llm_provider_timeout_seconds", 7)
    cached = (get_model, get_fallback_model, get_classification_chain)
    for factory in cached:
        factory.cache_clear()
    yield settings
    for factory in cached:
        factory.cache_clear()


@pytest.mark.parametrize("primary,secondary", [(OPENAI, GEMINI), (GEMINI, OPENAI)])
def test_provider_order_and_worker_cache(deployment, primary, secondary):
    deployment.llm_model = primary
    deployment.llm_fallback_model = secondary
    first, second = get_model(), get_fallback_model()
    assert first is get_model()
    assert second is get_fallback_model()
    assert get_classification_chain() is get_classification_chain()
    google, openai = (first, second) if primary == GEMINI else (second, first)
    assert google.google_api_key.get_secret_value() == "offline-google"
    assert google.max_retries == 1
    assert google.timeout == 7
    assert openai.openai_api_key.get_secret_value() == "offline-openai"
    assert openai.root_async_client.max_retries == 0
    assert openai.request_timeout == 7


@pytest.mark.parametrize("name", ["invalid", "unknown:m", "openai:", "google_genai: "])
def test_reject_invalid_provider_config(deployment, name):
    deployment.llm_model = name
    with pytest.raises(LLMConfigurationError):
        get_model()


@pytest.mark.parametrize(
    "provider,secret", [(OPENAI, "openai_api_key"), (GEMINI, "google_api_key")]
)
def test_only_configured_providers_need_keys(deployment, provider, secret):
    setattr(deployment, secret, SecretStr("  "))
    deployment.llm_model = GEMINI if provider == OPENAI else OPENAI
    deployment.llm_fallback_model = ""
    assert get_model() is not None
    assert get_fallback_model() is None
    get_fallback_model.cache_clear()
    deployment.llm_fallback_model = provider
    with pytest.raises(LLMConfigurationError):
        get_fallback_model()


def test_duplicate_model_is_rejected(deployment):
    deployment.llm_model = OPENAI
    deployment.llm_fallback_model = OPENAI
    with pytest.raises(LLMConfigurationError):
        get_fallback_model()
