"""Collector factory and parallel collection orchestration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from osint_monitor.collectors.academic_collector import AcademicCollector
from osint_monitor.collectors.base import BaseCollector, CollectionResult
from osint_monitor.collectors.html_collector import HtmlListingCollector
from osint_monitor.collectors.http import HttpClient
from osint_monitor.collectors.rss_collector import RssCollector
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.sources import Source, SourceCatalog
from osint_monitor.utils import get_logger

COLLECTABLE_TYPES = {"rss", "atom", "html"}
ACADEMIC_IDS = {"openalex", "crossref", "arxiv"}


def build_collector(
    settings: Settings,
    source: Source,
    catalog: TopicCatalog,
    client: HttpClient,
) -> BaseCollector | None:
    """Return the right collector for a source, or ``None`` if it is not pollable."""
    if source.type.value in {"rss", "atom"}:
        return RssCollector(settings, source, catalog, client)
    if source.type.value == "html":
        return HtmlListingCollector(settings, source, catalog, client)
    return None


class CollectorOrchestrator:
    """Collect from many sources without letting one failure stop the run."""

    def __init__(
        self,
        settings: Settings,
        catalog: TopicCatalog,
        source_catalog: SourceCatalog,
        *,
        client: HttpClient | None = None,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.source_catalog = source_catalog
        self.client = client or HttpClient(settings)
        self.sources = source_catalog.enabled_sources

    def close(self) -> None:
        self.client.close()

    def collect_source(self, source: Source) -> CollectionResult:
        collector = build_collector(self.settings, source, self.catalog, self.client)
        if collector is None:
            return CollectionResult(
                source_id=source.id,
                source_name=source.name,
                error=f"unsupported source type: {source.type.value}",
            )
        try:
            return collector.collect()
        except Exception as exc:
            get_logger(__name__).exception("collector_failed", source=source.id)
            return CollectionResult(
                source_id=source.id,
                source_name=source.name,
                error=f"{type(exc).__name__}: {exc}",
            )

    def collect(
        self,
        sources: list[Source] | None = None,
        *,
        max_workers: int | None = None,
    ) -> list[CollectionResult]:
        selected = [
            source
            for source in (sources if sources is not None else self.sources)
            if source.type.value in COLLECTABLE_TYPES
        ]
        workers = max_workers or self.settings.collector_max_workers
        results: list[CollectionResult] = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(self.collect_source, source): source for source in selected}
            for future in as_completed(futures):
                source = futures[future]
                try:
                    results.append(future.result())
                except Exception as exc:
                    results.append(
                        CollectionResult(
                            source_id=source.id,
                            source_name=source.name,
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    )
        results.sort(key=lambda result: result.source_id)
        return results


def collect_all(
    settings: Settings,
    catalog: TopicCatalog,
    source_catalog: SourceCatalog,
    *,
    sources: list[Source] | None = None,
    include_academic: bool = True,
    academic_since_days: int = 30,
    academic_topics: list[str] | None = None,
) -> list[CollectionResult]:
    """Run the complete collection plan (RSS/HTML plus academic providers)."""
    orchestrator = CollectorOrchestrator(settings, catalog, source_catalog)
    try:
        results = orchestrator.collect(sources)
        if include_academic:
            candidates = sources if sources is not None else orchestrator.sources
            academic_sources = [source for source in candidates if source.id in ACADEMIC_IDS]
            # An explicit empty selection means "collect nothing"; never fall
            # back to the full catalog in that case.
            if academic_sources:
                academic = AcademicCollector(
                    settings,
                    catalog,
                    orchestrator.client,
                    academic_sources,
                )
                results.extend(
                    academic.collect(
                        topic_ids=academic_topics,
                        since_days=academic_since_days,
                    )
                )
        return results
    finally:
        orchestrator.close()
