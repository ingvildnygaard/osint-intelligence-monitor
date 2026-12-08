"""End-to-end intelligence pipeline: collect, normalise, analyse, persist."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from osint_monitor.collectors import collect_all
from osint_monitor.config import Settings, TopicCatalog, load_topics
from osint_monitor.database.models import AnalysisRecord, Article, EventRecord, SourceHealth
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.ai_provider import AIProvider, build_ai_provider
from osint_monitor.intelligence.confidence_assessment import ConfidenceAssessor
from osint_monitor.intelligence.entity_extractor import rule_based_entities
from osint_monitor.intelligence.event_analysis import EventAnalyst
from osint_monitor.intelligence.event_detector import EventDetector
from osint_monitor.intelligence.implications import ImplicationEngine
from osint_monitor.intelligence.summarizer import Summarizer
from osint_monitor.research.research_orchestrator import ResearchOrchestrator
from osint_monitor.research.source_registry import build_registry
from osint_monitor.sources import SourceCatalog, load_catalog
from osint_monitor.utils import get_logger, to_iso, utcnow


@dataclass
class PipelineStats:
    """Observable results of one pipeline run."""

    run_id: str
    started_at: str
    finished_at: str | None = None
    sources_attempted: int = 0
    sources_ok: int = 0
    sources_failed: int = 0
    sources_empty: int = 0
    articles_collected: int = 0
    articles_new: int = 0
    articles_duplicate: int = 0
    events_detected: int = 0
    ai_available: bool = False
    ai_processed: int = 0
    ai_failed: int = 0
    ai_skipped: int = 0
    web_results: int = 0
    errors: list[str] = field(default_factory=list)
    collection: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "sources_attempted": self.sources_attempted,
            "sources_ok": self.sources_ok,
            "sources_failed": self.sources_failed,
            "sources_empty": self.sources_empty,
            "articles_collected": self.articles_collected,
            "articles_new": self.articles_new,
            "articles_duplicate": self.articles_duplicate,
            "events_detected": self.events_detected,
            "ai_available": self.ai_available,
            "ai_processed": self.ai_processed,
            "ai_failed": self.ai_failed,
            "ai_skipped": self.ai_skipped,
            "web_results": self.web_results,
            "errors": self.errors[:50],
        }


class IntelligencePipeline:
    """Run the complete monitoring and analysis cycle."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        repository: Repository | None = None,
        catalog: TopicCatalog | None = None,
        source_catalog: SourceCatalog | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.settings.ensure_directories()
        self.repository = repository or Repository(self.settings.database_path)
        self.repository.initialize()
        self.catalog = catalog or load_topics()
        self.source_catalog = source_catalog or load_catalog()
        self.repository.sync_sources(build_registry(self.source_catalog))

    def run(
        self,
        *,
        include_academic: bool = True,
        include_web_search: bool = False,
        web_topics: list[str] | None = None,
        use_ai: bool = True,
        ai_max_articles: int | None = None,
        ai_max_events: int | None = None,
        max_sources: int | None = None,
    ) -> PipelineStats:
        run_id = uuid.uuid4().hex
        stats = PipelineStats(run_id=run_id, started_at=to_iso(utcnow()))
        self.repository.start_pipeline_run(run_id)
        try:
            self._collect(stats, include_academic=include_academic, max_sources=max_sources)
            if include_web_search:
                self._web_research(stats, web_topics)
            self._detect_events(stats)
            self._analyse(
                stats,
                use_ai=use_ai,
                ai_max_articles=ai_max_articles,
                ai_max_events=ai_max_events,
            )
            stats.finished_at = to_iso(utcnow())
            self.repository.finish_pipeline_run(run_id, status="ok", stats=stats.as_dict())
        except Exception as exc:
            stats.errors.append(f"pipeline: {type(exc).__name__}: {exc}")
            stats.finished_at = to_iso(utcnow())
            self.repository.finish_pipeline_run(
                run_id, status="failed", stats=stats.as_dict(), error=str(exc)
            )
            get_logger(__name__).exception("pipeline_failed", run_id=run_id)
            raise
        return stats

    # ------------------------------------------------------------------ stages
    def _collect(
        self,
        stats: PipelineStats,
        *,
        include_academic: bool,
        max_sources: int | None,
    ) -> None:
        selected = self.source_catalog.enabled_sources
        if max_sources is not None:
            selected = selected[:max_sources]
        results = collect_all(
            self.settings,
            self.catalog,
            self.source_catalog,
            sources=selected,
            include_academic=include_academic,
        )
        stats.sources_attempted = len(results)
        for result in results:
            if result.status == "ok":
                stats.sources_ok += 1
            elif result.status == "empty":
                stats.sources_empty += 1
            else:
                stats.sources_failed += 1
                stats.errors.append(f"{result.source_id}: {result.error}")
            stats.collection.append(
                {
                    "source_id": result.source_id,
                    "source_name": result.source_name,
                    "status": result.status,
                    "articles": len(result.articles),
                    "error": result.error,
                }
            )
            self.repository.record_health(
                SourceHealth(
                    source_id=result.source_id,
                    checked_at=to_iso(utcnow()),
                    status="ok" if result.status == "ok" else "error",
                    http_status=result.http_status,
                    latency_ms=result.latency_ms,
                    items=len(result.articles),
                    error=result.error,
                )
            )
            stats.articles_collected += len(result.articles)
            for article in result.articles:
                if self.repository.insert_article(article):
                    stats.articles_new += 1
                    self._store_entities(article)
                else:
                    stats.articles_duplicate += 1
        get_logger(__name__).info(
            "collection_finished",
            new=stats.articles_new,
            duplicates=stats.articles_duplicate,
            sources=stats.sources_attempted,
        )

    def _store_entities(self, article: Article) -> None:
        text = " ".join(
            filter(None, [article.title, article.summary, (article.content or "")[:3000]])
        )
        entities = rule_based_entities(text, limit=15)
        if entities:
            self.repository.add_entities(
                article.id, [(entity.name, entity.type) for entity in entities]
            )

    def _web_research(self, stats: PipelineStats, topics: list[str] | None) -> None:
        chosen = topics or ["geopolitics", "defence_security"]
        orchestrator = ResearchOrchestrator(self.settings, self.catalog, self.repository)
        try:
            for topic_id in chosen[:3]:
                outcome = orchestrator.research_topic(topic_id, days=7, limit=10)
                stats.web_results += outcome.inserted
                stats.errors.extend(outcome.errors)
        finally:
            orchestrator.close()

    def _detect_events(self, stats: PipelineStats) -> None:
        since = to_iso(utcnow() - timedelta(days=7))
        articles = self.repository.list_articles(since=since, limit=3000, include_demo=False)
        detected = EventDetector().detect(articles)
        stats.events_detected = len(detected)
        for item in detected:
            self.repository.upsert_event(item.event)
            for article in item.articles:
                self.repository.link_event_article(item.event.id, article.id)
        get_logger(__name__).info("events_detected", count=len(detected))

    def _analyse(
        self,
        stats: PipelineStats,
        *,
        use_ai: bool,
        ai_max_articles: int | None,
        ai_max_events: int | None,
    ) -> None:
        provider: AIProvider | None = None
        if use_ai:
            provider = build_ai_provider(self.settings)
            if provider is not None:
                stats.ai_available = provider.available()

        self._store_event_assessments(provider)

        if provider is None or not stats.ai_available:
            if use_ai:
                stats.errors.append("AI unavailable: summaries left pending, no fallback text used")
            return

        limit = ai_max_articles or self.settings.ai_max_articles_per_run
        summarizer = Summarizer(provider)
        pending = self.repository.pending_articles(limit=limit)
        for article in pending:
            result = summarizer.summarize_article(article)
            if result.status == "processed":
                self.repository.save_analysis(
                    AnalysisRecord(
                        article_id=article.id,
                        kind="summary",
                        payload=result.payload,
                        model=result.model,
                        status="processed",
                    )
                )
                self.repository.set_ai_status(article.id, "processed")
                stats.ai_processed += 1
            elif result.status == "skipped":
                self.repository.set_ai_status(article.id, "skipped")
                stats.ai_skipped += 1
            else:
                stats.ai_failed += 1
                stats.errors.append(f"AI summary failed for {article.id}: {result.error}")
                self.repository.set_ai_status(article.id, "failed")

        if provider is not None:
            event_limit = (
                self.settings.ai_max_events_per_run if ai_max_events is None else ai_max_events
            )
            self._enrich_events_with_ai(provider, stats, limit=event_limit)

    def _store_event_assessments(self, provider: AIProvider | None) -> None:
        since = to_iso(utcnow() - timedelta(days=7))
        events = self.repository.list_events(since=since, limit=25, include_demo=False)
        implications = ImplicationEngine(provider)
        assessor = ConfidenceAssessor()
        for event in events:
            articles = self.repository.event_articles(event.id)
            if not articles:
                continue
            self._save_event_analysis(
                event,
                kind="confidence",
                payload=assessor.assess(event, articles).output.model_dump(),
                status="processed",
            )
            assessment = implications.assess(event, articles)
            self._save_event_analysis(
                event,
                kind="implications",
                payload=assessment.output.model_dump(),
                status=assessment.status,
                model=provider.model if provider and assessment.method == "ai" else None,
            )

    def _enrich_events_with_ai(
        self, provider: AIProvider, stats: PipelineStats, *, limit: int
    ) -> None:
        analyst = EventAnalyst(provider)
        since = to_iso(utcnow() - timedelta(days=7))
        if limit <= 0:
            return
        events = self.repository.list_events(
            since=since, limit=max(limit * 3, limit), include_demo=False
        )
        processed = 0
        for event in events:
            if processed >= limit:
                break
            # Do not spend local-model time re-analysing a development that
            # already has a validated AI brief.
            existing = self.repository.get_analysis(event_id=event.id, kind="event_brief")
            if existing is not None and existing.status == "processed":
                continue
            articles = self.repository.event_articles(event.id)
            if len(articles) < 2:
                continue
            result = analyst.analyse(event, articles)
            processed += 1
            if result.status == "processed":
                self._save_event_analysis(
                    event,
                    kind="event_brief",
                    payload=result.payload,
                    model=result.model,
                    status="processed",
                )
                stats.ai_processed += 1
            elif result.status == "failed":
                stats.ai_failed += 1
                stats.errors.append(f"AI event brief failed for {event.id}: {result.error}")

    def _save_event_analysis(
        self,
        event: EventRecord,
        *,
        kind: str,
        payload: dict[str, Any],
        status: str = "processed",
        model: str | None = None,
    ) -> None:
        self.repository.save_analysis(
            AnalysisRecord(
                event_id=event.id,
                kind=kind,
                payload=payload,
                model=model,
                status=status,
            )
        )


def run_pipeline(
    *,
    include_academic: bool = True,
    include_web_search: bool = False,
    use_ai: bool = True,
) -> PipelineStats:
    """Convenience wrapper used by the scheduler and CLI."""
    return IntelligencePipeline().run(
        include_academic=include_academic,
        include_web_search=include_web_search,
        use_ai=use_ai,
    )
