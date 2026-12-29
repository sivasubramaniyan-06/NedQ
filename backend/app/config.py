from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NEDQ_", env_file=".env", extra="ignore", env_ignore_empty=True
    )

    reference_url: str = "http://127.0.0.1:8100"
    reference_read_only_token: str | None = None
    database_path: str = "./data/nedq.sqlite3"
    llm_provider: str = "local_diagnostic"
    openai_api_key: str | None = None
    openai_model: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str | None = None
    max_llm_calls: int = Field(default=10, ge=1, le=50)
    max_provider_requests: int = Field(default=20, ge=1, le=100)
    max_model_tokens: int = Field(default=1_000_000, ge=1)
    max_model_input_tokens: int = Field(default=500_000, ge=1)
    max_model_output_tokens: int = Field(default=4096, ge=1, le=32768)
    max_model_cost_usd: float | None = Field(default=None, gt=0)
    model_input_usd_per_million: float | None = Field(default=None, ge=0)
    model_output_usd_per_million: float | None = Field(default=None, ge=0)
    max_investigation_seconds: int = Field(default=120, ge=1, le=900)
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    max_repeated_tool_calls: int = Field(default=2, ge=1, le=10)
    provider_retry_count: int = Field(default=2, ge=0, le=3)
    provider_timeout_seconds: int = Field(default=20, ge=1, le=120)
    admin_password: SecretStr | None = None
    cloud_inference_enabled: bool = True
    monitoring_interval_seconds: int = 30
    monitoring_minimum_samples: int = 2
    monitoring_mode: str = "manual"


settings = Settings()
