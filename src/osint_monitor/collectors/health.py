"""Source health monitoring."""

from __future__ import annotations

import feedparser

from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings
from osint_monitor.database.models import SourceHealth
from osint_monitor.database.repository import Repository
from osint_monitor.sources import Source
from osint_monitor.utils import get_logger, to_iso


class SourceHealthChecker:
    """Probe configured sources and record reachability and latency."""

    def __init__(self, settings: Settings, *, client: HttpClient | None = None) -> None:
        self.settings = settings
        self.client = client or HttpClient(settings)

    def close(self) -> None:
        self.client.close()

    def check(self, source: Source) -> SourceHealth:
        url = str(source.probe_url or source.url)
        fetch = self.client.get(url, headers=dict(source.headers))
        checked_at = to_iso()
        if fetch.response is None:
            return SourceHealth(
                source_id=source.id,
                checked_at=checked_at,
                status="error",
                latency_ms=fetch.latency_ms,
                error=fetch.error or "no response",
            )
        http_status = fetch.status_code or 0
        if http_status == 429:
            return SourceHealth(
                source_id=source.id,
                checked_at=checked_at,
                status="rate_limited",
                http_status=http_status,
                latency_ms=fetch.latency_ms,
                error="rate limited but reachable",
            )
        if not fetch.ok:
            return SourceHealth(
                source_id=source.id,
                checked_at=checked_at,
                status="error",
                http_status=http_status,
                latency_ms=fetch.latency_ms,
                error=f"HTTP {http_status}",
            )
        items = 0
        if source.type.value in {"rss", "atom"}:
            parsed = feedparser.parse(fetch.response.content)
            items = len(parsed.entries)
        return SourceHealth(
            source_id=source.id,
            checked_at=checked_at,
            status="ok",
            http_status=http_status,
            latency_ms=fetch.latency_ms,
            items=items,
        )

    def check_all(self, sources: list[Source], repository: Repository) -> list[SourceHealth]:
        results: list[SourceHealth] = []
        for source in sources:
            try:
                health = self.check(source)
            except Exception as exc:
                get_logger(__name__).warning("health_check_failed", source=source.id)
                health = SourceHealth(
                    source_id=source.id,
                    checked_at=to_iso(),
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                )
            repository.record_health(health)
            results.append(health)
        return results
