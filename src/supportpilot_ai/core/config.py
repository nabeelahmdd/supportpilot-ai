from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = (
        "postgresql+asyncpg://supportpilot:postgres@127.0.0.1:5436/supportpilot"
    )
    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    ai_required: bool = False
    llm_model: str = "google_genai:gemini-3.1-flash-lite"
    llm_fallback_model: str | None = None
    llm_max_output_tokens: int = Field(default=1024, ge=1)
    llm_provider_timeout_seconds: float = Field(default=10, gt=0)
    llm_timeout_seconds: float = Field(default=30, gt=0)
    redis_url: SecretStr | None = None
    app_env: str = "development"
    tenant_id: str = "demo"
    langsmith_tracing: bool = False
    langsmith_required: bool = False
    langsmith_project: str = "supportpilot"
    langsmith_api_key: SecretStr | None = None
    llm_failure_threshold: int = Field(default=5, ge=1)
    llm_cooldown_seconds: int = Field(default=30, ge=1)
    stream_batch_bytes: int = Field(default=1024, ge=4, le=65536)
    stream_flush_ms: int = Field(default=50, ge=1, le=1000)
    stream_first_text_seconds: float = Field(default=5, gt=0)
    stream_idle_seconds: float = Field(default=15, gt=0)
    stream_send_seconds: float = Field(default=10, gt=0)
    classification_worker_limit: int = Field(default=16, ge=1)
    classification_global_limit: int = Field(default=0, ge=0)
    stream_worker_limit: int = Field(default=32, ge=1)
    stream_global_limit: int = Field(default=0, ge=0)
    stream_metrics_enabled: bool = False

    @property
    def require_models(self) -> bool:
        return self.ai_required or self.app_env.strip().lower() in {
            "prod",
            "production",
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
