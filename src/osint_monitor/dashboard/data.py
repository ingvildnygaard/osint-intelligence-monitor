"""Dashboard data access and dataframe builders (Streamlit-independent)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd

from osint_monitor.config import Settings, TopicCatalog, load_topics
from osint_monitor.database.models import Article, EventRecord
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.ai_provider import build_ai_provider
from osint_monitor.intelligence.trend_analysis import TrendAnalyzer, TrendReport
from osint_monitor.research.source_registry import build_registry
from osint_monitor.sources import SourceCatalog, load_catalog
from osint_monitor.utils import to_iso, utcnow


class DashboardData:
    """Read-only facade used by every dashboard page."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        repository: Repository | None = None,
        catalog: TopicCatalog | None = None,
        source_catalog: SourceCatalog | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.repository = repository or Repository(self.settings.database_path)
        self.repository.initialize()
        self.catalog = catalog or load_topics()
        self.source_catalog = source_catalog or load_catalog()
        self.repository.sync_sources(build_registry(self.source_catalog))

    # ------------------------------------------------------------------ basics
    def stats(self) -> dict[str, Any]:
        return self.repository.stats(since=to_iso(utcnow() - timedelta(days=1)))

    def has_demo_data(self) -> bool:
        return self.repository.count_articles(category="demo") > 0 or any(
            event.is_demo for event in self.repository.list_events(limit=200)
        )

    def topic_options(self) -> dict[str, str]:
        return {topic.id: topic.label for topic in self.catalog.topics}

    def label(self, topic_id: str) -> str:
        return self.catalog.label(topic_id)

    # ---------------------------------------------------------------- articles
    def articles(
        self,
        *,
        category: str | None = None,
        topic: str | None = None,
        country: str | None = None,
        source_id: str | None = None,
        days: int | None = None,
        search: str | None = None,
        ai_status: str | None = None,
        limit: int = 500,
    ) -> list[Article]:
        since = to_iso(utcnow() - timedelta(days=days)) if days else None
        return self.repository.list_articles(
            category=category,
            topic=topic,
            country=country,
            source_id=source_id,
            since=since,
            search=search,
            ai_status=ai_status,
            limit=limit,
        )

    def article_frame(self, articles: list[Article]) -> pd.DataFrame:
        rows = []
        for article in articles:
            rows.append(
                {
                    "title": article.title,
                    "url": article.url,
                    "source": article.source_name,
                    "category": article.category,
                    "published": (article.published_at or article.fetched_at or "")[:16].replace(
                        "T", " "
                    ),
                    "country": article.country or "",
                    "topics": ", ".join(self.catalog.label(topic) for topic in article.topics),
                    "relevance": round(article.relevance_score, 2),
                    "ai": article.ai_status,
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "title",
                "url",
                "source",
                "category",
                "published",
                "country",
                "topics",
                "relevance",
                "ai",
            ],
        )

    def article_detail(self, article_id: str) -> dict[str, Any] | None:
        article = self.repository.get_article(article_id)
        if article is None:
            return None
        summary = self.repository.get_analysis(article_id=article.id, kind="summary")
        entities = self.repository.article_entities(article.id)
        return {
            "article": article,
            "summary": summary.payload if summary else None,
            "summary_status": summary.status if summary else "pending",
            "entities": entities,
        }

    # ------------------------------------------------------------------ events
    def events(
        self,
        *,
        days: int = 7,
        category: str | None = None,
        limit: int = 100,
    ) -> list[EventRecord]:
        since = to_iso(utcnow() - timedelta(days=days))
        return self.repository.list_events(since=since, category=category, limit=limit)

    def event_frame(self, events: list[EventRecord]) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "title": event.title,
                    "category": self.catalog.label(event.category),
                    "country": event.country or "",
                    "region": event.region or "",
                    "first_seen": (event.first_seen or "")[:16].replace("T", " "),
                    "last_seen": (event.last_seen or "")[:16].replace("T", " "),
                    "items": event.article_count,
                    "significance": round(event.significance, 2),
                    "confidence": event.confidence,
                }
                for event in events
            ],
            columns=[
                "title",
                "category",
                "country",
                "region",
                "first_seen",
                "last_seen",
                "items",
                "significance",
                "confidence",
            ],
        )

    def event_bundle(self, event_id: str) -> dict[str, Any] | None:
        event = self.repository.get_event(event_id)
        if event is None:
            return None
        articles = self.repository.event_articles(event.id)
        analyses: dict[str, dict[str, Any]] = {}
        statuses: dict[str, str] = {}
        for kind in ("event_brief", "implications", "confidence", "event_summary"):
            analysis = self.repository.get_analysis(event_id=event.id, kind=kind)
            if analysis:
                analyses[kind] = analysis.payload
                statuses[kind] = analysis.status
        return {
            "event": event,
            "articles": articles,
            "analyses": analyses,
            "statuses": statuses,
        }

    # --------------------------------------------------------------- analytics
    def daily_volume(self, days: int = 30) -> pd.DataFrame:
        rows = self.repository.daily_counts(days=days)
        frame = pd.DataFrame(rows, columns=["day", "count"])
        if not frame.empty:
            # Plotly otherwise treats ISO date strings as numeric categories,
            # producing a nonsensical 2050/2100/2150 axis.
            frame["day"] = pd.to_datetime(frame["day"], errors="coerce")
            frame = frame.dropna(subset=["day"]).sort_values("day")
            frame["count"] = frame["count"].astype(int)
        return frame

    def topic_distribution(self, days: int = 30) -> pd.DataFrame:
        counts = self.repository.topic_counts(days=days)
        return pd.DataFrame(
            [{"topic": self.catalog.label(key), "count": value} for key, value in counts.items()],
            columns=["topic", "count"],
        )

    def country_distribution(self, days: int = 30) -> pd.DataFrame:
        articles = self.articles(days=days, limit=3000)
        counts: dict[str, int] = {}
        for article in articles:
            if article.country:
                counts[article.country] = counts.get(article.country, 0) + 1
        frame = pd.DataFrame(
            [{"country": key, "count": value} for key, value in counts.items()],
            columns=["country", "count"],
        )
        return frame.sort_values("count", ascending=False).head(15)

    def trend(self, days: int = 14, *, with_ai: bool = False) -> TrendReport:
        provider = build_ai_provider(self.settings) if with_ai else None
        return TrendAnalyzer(self.repository, self.catalog, provider).analyze(days=days)

    # ----------------------------------------------------------------- sources
    def source_frame(self) -> pd.DataFrame:
        records = {record.id: record for record in self.repository.list_sources()}
        catalog_sources = {source.id: source for source in self.source_catalog.sources}
        rows = []
        for source_id, source in catalog_sources.items():
            record = records.get(source_id)
            rows.append(
                {
                    "name": source.name,
                    "id": source_id,
                    "category": source.category,
                    "type": source.type.value,
                    "country": record.country if record else "",
                    "reliability": record.reliability if record else "unrated",
                    "status": record.status
                    if record
                    else ("active" if source.enabled else "disabled"),
                    "enabled": source.enabled,
                    "last_checked": (record.last_checked or "")[:16].replace("T", " ")
                    if record
                    else "",
                    "failures": record.consecutive_failures if record else 0,
                    "url": str(source.url),
                    "topics": ", ".join(
                        self.catalog.label(t) for t in (record.topics if record else [])
                    ),
                }
            )
        return pd.DataFrame(rows)

    def health_frame(self, limit: int = 200) -> pd.DataFrame:
        return pd.DataFrame(self.repository.recent_health(limit=limit))

    def pipeline_frame(self, limit: int = 20) -> pd.DataFrame:
        rows = []
        for run in self.repository.list_pipeline_runs(limit=limit):
            stats = run.stats
            rows.append(
                {
                    "run_id": run.id[:10],
                    "started": run.started_at[:19].replace("T", " "),
                    "finished": (run.finished_at or "")[:19].replace("T", " "),
                    "status": run.status,
                    "sources": stats.get("sources_attempted", 0),
                    "new_articles": stats.get("articles_new", 0),
                    "events": stats.get("events_detected", 0),
                    "ai": stats.get("ai_processed", 0),
                    "errors": len(stats.get("errors", [])),
                }
            )
        return pd.DataFrame(rows)

    # ---------------------------------------------------------------- reports
    def reports(self, *, kind: str | None = None, limit: int = 60) -> list[Any]:
        return self.repository.list_reports(kind=kind, limit=limit)

    def report_frame(self, kind: str | None = None) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "id": report.id,
                    "date": report.report_date,
                    "kind": report.kind,
                    "title": report.title,
                    "articles": report.stats.get("articles", 0),
                    "events": report.stats.get("events", 0),
                    "created": report.created_at[:19].replace("T", " "),
                }
                for report in self.reports(kind=kind)
            ]
        )

    # ---------------------------------------------------------------- AI status
    def ai_status(self) -> dict[str, Any]:
        provider = build_ai_provider(self.settings)
        if provider is None:
            return {
                "enabled": False,
                "available": False,
                "provider": None,
                "model": None,
                "models": [],
            }
        models = provider.list_models() if hasattr(provider, "list_models") else []
        return {
            "enabled": True,
            "available": provider.available(),
            "provider": provider.label,
            "model": provider.model,
            "models": models,
        }
