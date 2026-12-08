"""Government collector: national government and ministry publications."""

from __future__ import annotations

from typing import ClassVar

from osint_monitor.collectors.base import CollectionResult
from osint_monitor.collectors.http import HttpClient
from osint_monitor.collectors.registry import CollectorOrchestrator
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.sources import Source, SourceCatalog


class GovernmentCollector:
    """Collect national government, foreign ministry and defence publications."""

    categories: ClassVar[set[str]] = {"government"}

    def __init__(
        self,
        settings: Settings,
        catalog: TopicCatalog,
        source_catalog: SourceCatalog,
        *,
        client: HttpClient | None = None,
    ) -> None:
        self.orchestrator = CollectorOrchestrator(settings, catalog, source_catalog, client=client)

    def collect(self, sources: list[Source] | None = None) -> list[CollectionResult]:
        candidates = sources if sources is not None else self.orchestrator.sources
        selected = [
            source for source in candidates if source.category in self.categories and source.enabled
        ]
        return self.orchestrator.collect(selected)
