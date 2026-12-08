"""Tests for structured JSON logging."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from osint_monitor.logging_config import configure_logging, get_logger


def test_json_logging_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json_logs=True)
    get_logger("test").info("hello_event", answer=42)

    captured = capsys.readouterr()
    payload = json.loads(captured.out.strip().splitlines()[-1])
    assert payload["event"] == "hello_event"
    assert payload["answer"] == 42
    assert payload["level"] == "info"
    assert payload["logger"] == "test"
    assert "timestamp" in payload


def test_json_logging_to_file(tmp_path: Path) -> None:
    log_file = tmp_path / "nested" / "app.jsonl"
    configure_logging(level="DEBUG", json_logs=True, log_file=log_file)
    get_logger("test.file").warning("file_event", source="unit-test")

    payloads = [json.loads(line) for line in log_file.read_text().splitlines() if line]
    assert any(item["event"] == "file_event" and item["source"] == "unit-test" for item in payloads)


def test_console_logging_is_not_json(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json_logs=False)
    get_logger("test.console").info("readable_event", value=1)

    captured = capsys.readouterr()
    assert "readable_event" in captured.out
    assert "value=1" in captured.out
