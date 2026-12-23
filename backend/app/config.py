from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NEDQ_", env_file=".env", extra="ignore")

    reference_url: str = "http://127.0.0.1:8100"
    reference_read_only_token: str | None = None
    database_path: str = "./data/nedq.sqlite3"
    llm_provider: str = "local_diagnostic"
    openai_api_key: str | None = None
    openai_model: str | None = None
    max_investigation_seconds: int = 90
    max_tool_calls: int = 12
    monitoring_interval_seconds: int = 30


settings = Settings()
