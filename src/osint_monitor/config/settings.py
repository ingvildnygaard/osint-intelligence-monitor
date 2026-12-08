"""Application settings loaded from environment variables and ``.env``.

All variables use the ``OSINT_`` prefix, for example ``OSINT_LOG_LEVEL`` or
``OSINT_OLLAMA_MODEL``. Values in the process environment win over ``.env``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration for the OSINT platform."""

    model_config = SettingsConfigDict(
        env_prefix="OSINT_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Runtime
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=True)
    timezone: str = Field(default="UTC")

    # Local model (Ollama)
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="qwen2.5-coder:3b")
    ollama_timeout_seconds: float = Field(default=180.0, gt=0)
    ai_enabled: bool = Field(default=True)
    ai_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    ai_max_articles_per_run: int = Field(default=20, ge=0)
    ai_max_events_per_run: int = Field(default=3, ge=0)
    ai_num_ctx: int = Field(default=4096, ge=512)

    # Optional authenticated cloud provider (never required)
    cloud_ai_base_url: str | None = Field(default=None)
    cloud_ai_api_key: str | None = Field(default=None)
    cloud_ai_model: str | None = Field(default=None)

    # HTTP clients for research sources
    http_timeout_seconds: float = Field(default=30.0, gt=0)
    http_user_agent: str = Field(
        default="OSINT-Intel-Platform/0.1 (research; contact in OSINT_CONTACT_EMAIL)"
    )
    contact_email: str | None = Field(default=None)
    collector_max_items_per_source: int = Field(default=40, ge=1)
    collector_max_workers: int = Field(default=6, ge=1, le=32)

    # Research / search
    search_max_results: int = Field(default=25, ge=1, le=200)
    web_extraction_enabled: bool = Field(default=True)
    web_extraction_max_chars: int = Field(default=6000, ge=500)

    # Filesystem
    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    reports_dir: Path = Field(default=PROJECT_ROOT / "reports")
    logs_dir: Path = Field(default=PROJECT_ROOT / "logs")
    config_dir: Path = Field(default=PROJECT_ROOT / "config")

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = value.upper()
        if upper not in valid:
            raise ValueError(f"log_level must be one of {sorted(valid)}, got {value!r}")
        return upper

    @property
    def database_path(self) -> Path:
        """SQLite database location."""
        return self.data_dir / "osint.db"

    @property
    def topics_path(self) -> Path:
        return self.config_dir / "topics.yaml"

    @property
    def sources_path(self) -> Path:
        return self.config_dir / "sources.yaml"

    def ensure_directories(self) -> None:
        """Create the runtime directories if they do not exist yet."""
        for directory in (self.data_dir, self.reports_dir, self.logs_dir):
            directory.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Build settings from the environment."""
    return Settings()
