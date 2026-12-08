"""Tests for application settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from osint_monitor.config import Settings


def make_settings(**overrides: Any) -> Settings:
    """Build settings without reading a developer's local .env file."""
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


def test_defaults_are_sane() -> None:
    settings = make_settings()
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.ollama_base_url == "http://127.0.0.1:11434"
    assert settings.ollama_model == "qwen2.5-coder:3b"
    assert settings.data_dir.name == "data"


def test_environment_variable_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OSINT_LOG_LEVEL", "debug")
    monkeypatch.setenv("OSINT_OLLAMA_MODEL", "test-model:1b")
    settings = make_settings()
    assert settings.log_level == "DEBUG"
    assert settings.ollama_model == "test-model:1b"


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(log_level="VERBOSE")


def test_directories_can_be_created(tmp_path: Path) -> None:
    base = tmp_path / "runtime"
    settings = make_settings(
        data_dir=base / "data",
        reports_dir=base / "reports",
        logs_dir=base / "logs",
    )
    settings.ensure_directories()
    assert settings.data_dir.is_dir()
    assert settings.reports_dir.is_dir()
    assert settings.logs_dir.is_dir()
