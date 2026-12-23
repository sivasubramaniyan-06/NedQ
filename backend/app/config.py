from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NEDQ_", env_file=".env", extra="ignore")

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
    provider_timeout_seconds: int = 20
    max_llm_calls: int = 10
    max_investigation_seconds: int = 120
    max_tool_calls: int = 20
    max_repeated_tool_calls: int = 2
    monitoring_interval_seconds: int = 30
    monitoring_minimum_samples: int = 2
    monitoring_mode: str = "manual"


settings = Settings()
