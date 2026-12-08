"""Shared pytest fixtures and helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest

from osint_monitor.collectors.http import FetchResult
from osint_monitor.config import Settings, TopicCatalog, load_topics
from osint_monitor.database.models import Article
from osint_monitor.database.repository import Repository
from osint_monitor.utils import to_iso, utcnow


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-network",
        action="store_true",
        default=False,
        help="run live network integration tests (slow, real providers)",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-network"):
        return
    skip = pytest.mark.skip(reason="live network test: run with --run-network")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    runtime = tmp_path / "runtime"
    result = Settings(  # type: ignore[call-arg]
        _env_file=None,
        data_dir=runtime / "data",
        reports_dir=runtime / "reports",
        logs_dir=runtime / "logs",
    )
    result.ensure_directories()
    return result


@pytest.fixture
def repository(settings: Settings) -> Repository:
    repo = Repository(settings.database_path)
    repo.initialize()
    return repo


@pytest.fixture
def catalog() -> TopicCatalog:
    return load_topics()


@pytest.fixture
def article_factory() -> Any:
    return make_article


@pytest.fixture
def fake_client() -> Any:
    def factory(responses: dict[str, Any]) -> FakeHttpClient:
        return FakeHttpClient(responses)

    return factory


def make_article(
    *,
    article_id: str = "article-1",
    source_id: str = "test-source",
    source_name: str = "Test Source",
    category: str = "news",
    title: str = "Energy security talks resume in Brussels",
    url: str | None = None,
    summary: str | None = "Ministers met to discuss gas supply and pipeline security.",
    content: str
    | None = "Ministers met in Brussels to discuss gas supply, pipeline security and storage.",
    published_at: str | None = None,
    topics: list[str] | None = None,
    relevance_score: float = 0.6,
    country: str | None = "Belgium",
    **overrides: Any,
) -> Article:
    """Build a valid article for tests."""
    payload: dict[str, Any] = {
        "id": article_id,
        "source_id": source_id,
        "source_name": source_name,
        "category": category,
        "title": title,
        "url": url or f"https://example.org/{article_id}",
        "fetched_at": to_iso(utcnow()),
        "published_at": published_at or to_iso(utcnow()),
        "summary": summary,
        "content": content,
        "topics": topics or ["energy_security"],
        "relevance_score": relevance_score,
        "country": country,
    }
    payload.update(overrides)
    return Article(**payload)


@dataclass
class FakeHttpClient:
    """Minimal HttpClient stand-in that returns canned responses by URL fragment."""

    responses: dict[str, Any] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)
    default_status: int = 404

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> FetchResult:
        self.calls.append({"url": url, "headers": headers, "params": params})
        for fragment, response in self.responses.items():
            if fragment not in url:
                continue
            if isinstance(response, Exception):
                return FetchResult(response=None, error=str(response), latency_ms=1)
            if callable(response):
                response = response(url, params)
            if isinstance(response, bytes):
                response = httpx.Response(200, content=response)
            if isinstance(response, str):
                response = httpx.Response(200, text=response)
            if isinstance(response, dict):
                response = httpx.Response(200, json=response)
            if isinstance(response, int):
                response = httpx.Response(response, text="")
            try:
                _ = response.request
            except RuntimeError:
                response.request = httpx.Request("GET", url)
            return FetchResult(response=response, latency_ms=1)
        return FetchResult(response=httpx.Response(self.default_status, text=""), latency_ms=1)

    def close(self) -> None:
        return None


def json_body(payload: Any) -> bytes:
    return json.dumps(payload).encode("utf-8")
