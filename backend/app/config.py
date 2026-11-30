from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_APP_PARENT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = _APP_PARENT.parent if _APP_PARENT.name == "backend" else _APP_PARENT
BACKEND_ROOT = _APP_PARENT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str | None = None
    db_auto_migrate: bool = True
    environment: Literal["dev", "test", "prod"] = "dev"
    storage_path: Path = PROJECT_ROOT / "storage"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    max_upload_mb: int = Field(default=100, gt=0)
    max_edit_mb: int = Field(default=1, gt=0)
    worker_mode: Literal["inline", "external"] = "inline"
    worker_poll_interval_seconds: float = Field(default=0.25, gt=0)
    worker_lease_seconds: int = Field(default=30, ge=1)
    worker_heartbeat_seconds: int = Field(default=5, ge=1)
    worker_retry_backoff_seconds: int = Field(default=1, ge=0)
    artifact_cache_size: int = Field(default=8, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False
    public_base_url: AnyHttpUrl = "http://localhost:8000"
    retention_days: int = Field(default=30, ge=1)
    jwt_secret: SecretStr = SecretStr("change-me")
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = Field(default=30, ge=1)
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_base_url: AnyHttpUrl | None = None
    llm_timeout_seconds: int = Field(default=60, ge=1)
    llm_api_key: SecretStr | None = None
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = Field(default=32, ge=1)
    runner_timeout_seconds: int = Field(default=300, ge=1)
    runner_memory_mb: int = Field(default=1024, ge=64)
    enable_test_runner: bool = True
    cli_block_threshold: float = Field(default=45.0, ge=0.0, le=100.0)
    dashboard_url: str = "http://localhost:5173"
    slack_webhook_url: SecretStr | None = None
    discord_webhook_url: SecretStr | None = None
    generic_webhook_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: str = "alerts@ripplegraph.local"
    smtp_use_tls: bool = True
    notification_recipients: list[str] = Field(default_factory=list)
    notification_timeout_seconds: float = Field(default=10.0, gt=0)
    notification_max_retries: int = Field(default=2, ge=0, le=5)
    notification_retry_backoff_seconds: float = Field(default=0.5, ge=0)
    github_token: SecretStr | None = None

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Fail closed because insecure production defaults expose data and signing keys."""
        if self.environment == "prod":
            secret = self.jwt_secret.get_secret_value().strip()
            if not secret or secret == "change-me":
                raise ValueError("JWT_SECRET must be set to a non-default value in prod")
            if "*" in self.cors_origins:
                raise ValueError("CORS_ORIGINS must not contain '*' in prod")
            if self.llm_provider and (
                self.llm_api_key is None or not self.llm_api_key.get_secret_value().strip()
            ):
                raise ValueError("LLM_API_KEY must be set when LLM_PROVIDER is enabled in prod")
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_edit_bytes(self) -> int:
        return self.max_edit_mb * 1024 * 1024


settings = Settings()
