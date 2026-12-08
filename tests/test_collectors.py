"""Collector tests with mocked HTTP responses."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import HttpUrl

from osint_monitor.collectors.health import SourceHealthChecker
from osint_monitor.collectors.html_collector import HtmlListingCollector
from osint_monitor.collectors.registry import CollectorOrchestrator
from osint_monitor.collectors.rss_collector import RssCollector
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.repository import Repository
from osint_monitor.sources import Source, SourceCatalog
from osint_monitor.sources.models import SourceType

RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Test Feed</title>
<item>
  <title>Energy security talks resume in Brussels</title>
  <link>https://example.org/articles/energy-talks?utm_source=rss</link>
  <description>Ministers discuss gas supply and pipeline security.</description>
  <pubDate>Sun, 07 Dec 2026 06:00:00 GMT</pubDate>
  <author>Test Reporter</author>
</item>
<item>
  <title>Cyber attack disrupts port operations</title>
  <link>https://example.org/articles/cyber-port</link>
  <description>A ransomware incident affected logistics.</description>
  <pubDate>Sat, 06 Dec 2026 22:00:00 GMT</pubDate>
</item>
</channel></rss>
"""


def make_source(source_id: str = "test-feed", source_type: SourceType = SourceType.RSS) -> Source:
    return Source(
        id=source_id,
        name="Test Feed",
        category="media",
        type=source_type,
        url=HttpUrl("https://example.org/feed"),
    )


def test_rss_collector_parses_and_normalises(
    settings: Settings, catalog: TopicCatalog, fake_client: Any
) -> None:
    client = fake_client({"example.org/feed": RSS_XML})
    result = RssCollector(settings, make_source(), catalog, client).collect()
    assert result.status == "ok"
    assert len(result.articles) == 2
    first = result.articles[0]
    assert first.source_id == "test-feed"
    assert first.canonical_url == "https://example.org/articles/energy-talks"
    assert first.published_at is not None and first.published_at.startswith("2026-12-07")
    assert first.author == "Test Reporter"
    assert "energy_security" in first.topics
    assert first.url.startswith("https://example.org/")


def test_rss_collector_records_http_errors(
    settings: Settings, catalog: TopicCatalog, fake_client: Any
) -> None:
    client = fake_client({"example.org/feed": httpx.Response(503, text="down")})
    result = RssCollector(settings, make_source(), catalog, client).collect()
    assert result.status == "error"
    assert result.http_status == 503
    assert result.error


def test_rss_collector_handles_malformed_feed(
    settings: Settings, catalog: TopicCatalog, fake_client: Any
) -> None:
    client = fake_client({"example.org/feed": b"not xml at all"})
    result = RssCollector(settings, make_source(), catalog, client).collect()
    assert result.status == "error"
    assert "feed parse error" in (result.error or "")


def test_html_collector_extracts_article_links(
    settings: Settings, catalog: TopicCatalog, fake_client: Any
) -> None:
    html = """
    <html><body><main>
      <a href="/research/energy-outlook-2027">Energy Outlook 2027: supply and demand projections</a>
      <a href="/about">About us</a>
      <a href="https://other.example.org/x">External article that should be skipped entirely</a>
    </main></body></html>
    """
    source = make_source("test-html", SourceType.HTML)
    source = source.model_copy(update={"url": "https://example.org/research"})
    client = fake_client({"example.org/research": html})
    result = HtmlListingCollector(settings, source, catalog, client).collect()
    assert result.status == "ok"
    assert len(result.articles) == 1
    assert result.articles[0].url == "https://example.org/research/energy-outlook-2027"


def test_health_checker_reports_ok_rate_limit_and_error(
    settings: Settings, repository: Repository, fake_client: Any
) -> None:
    source = make_source()
    ok_client = fake_client({"example.org/feed": RSS_XML})
    checker = SourceHealthChecker(settings, client=ok_client)
    health = checker.check(source)
    assert health.status == "ok"
    assert health.items == 2

    limited = SourceHealthChecker(
        settings, client=fake_client({"example.org/feed": httpx.Response(429)})
    ).check(source)
    assert limited.status == "rate_limited"
    failed = SourceHealthChecker(
        settings, client=fake_client({"example.org/feed": httpx.Response(500)})
    ).check(source)
    assert failed.status == "error"


def test_orchestrator_isolates_a_failing_source(
    settings: Settings,
    catalog: TopicCatalog,
    fake_client: Any,
) -> None:
    good = make_source("good-feed")
    bad = good.model_copy(update={"id": "bad-feed", "url": "https://example.net/broken"})
    catalog_obj = SourceCatalog(sources=[good, bad])
    client = fake_client(
        {
            "example.org/feed": RSS_XML,
            "example.net/broken": httpx.Response(500),
        }
    )
    orchestrator = CollectorOrchestrator(settings, catalog, catalog_obj, client=client)
    results = orchestrator.collect()
    statuses = {result.source_id: result.status for result in results}
    assert statuses == {"good-feed": "ok", "bad-feed": "error"}
    good_result = next(result for result in results if result.source_id == "good-feed")
    assert len(good_result.articles) == 2


def test_orchestrator_skips_unsupported_types(
    settings: Settings, catalog: TopicCatalog, fake_client: Any
) -> None:
    api_source = Source(
        id="api-source",
        name="API Source",
        category="scholarly",
        type=SourceType.API,
        url=HttpUrl("https://api.example.org/works"),
    )
    source_catalog = SourceCatalog(sources=[api_source])
    orchestrator = CollectorOrchestrator(settings, catalog, source_catalog, client=fake_client({}))
    assert orchestrator.collect() == []
    result = orchestrator.collect_source(api_source)
    assert result.status == "error"
    assert "unsupported source type" in (result.error or "")
