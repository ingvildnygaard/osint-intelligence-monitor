"""Database repository tests (real SQLite, no mocks)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from osint_monitor.database.models import (
    AnalysisRecord,
    EventRecord,
    ReportRecord,
    SourceHealth,
    SourceRecord,
)
from osint_monitor.database.repository import Repository
from osint_monitor.utils import to_iso, utcnow


def test_insert_is_idempotent(repository: Repository, article_factory: Any) -> None:
    article = article_factory()
    assert repository.insert_article(article) is True
    assert repository.insert_article(article) is False
    assert repository.insert_article(article.model_copy(update={"id": "another"})) is False
    assert repository.count_articles() == 1


def test_filters_search_and_pagination(repository: Repository, article_factory: Any) -> None:
    repository.insert_article(article_factory(article_id="a1", title="Gas pipeline attacked"))
    repository.insert_article(
        article_factory(
            article_id="a2",
            title="Election result announced",
            topics=["political_development"],
            country="France",
            source_id="other-source",
        )
    )
    assert len(repository.list_articles(topic="energy_security")) == 1
    assert len(repository.list_articles(country="France")) == 1
    assert len(repository.list_articles(source_id="other-source")) == 1
    assert len(repository.list_articles(search="election")) == 1
    assert len(repository.list_articles(limit=1, offset=0)) == 1
    injected = repository.list_articles(search="' OR 1=1 --")
    assert injected == []


def test_stats_and_daily_counts(repository: Repository, article_factory: Any) -> None:
    repository.insert_article(article_factory(article_id="a1"))
    repository.insert_article(article_factory(article_id="a2", category="academic"))
    stats = repository.stats(since=to_iso(utcnow() - timedelta(days=1)))
    assert stats["total_articles"] == 2
    assert stats["recent_articles"] == 2
    assert stats["by_category"]["news"] == 1
    assert "energy_security" in stats["by_topic"]
    assert repository.daily_counts(days=2)
    assert repository.topic_counts(days=2)["energy_security"] >= 1


def test_entities_roundtrip(repository: Repository, article_factory: Any) -> None:
    article = article_factory()
    repository.insert_article(article)
    repository.add_entities(article.id, [("NATO", "organization"), ("Belgium", "country")])
    entities = repository.article_entities(article.id)
    assert ("NATO", "organization") in entities
    assert repository.entity_counts(days=2)


def test_events_and_analyses(repository: Repository, article_factory: Any) -> None:
    article = article_factory()
    repository.insert_article(article)
    event = EventRecord(
        id="event-1",
        title="Gas pipeline security talks",
        summary="Ministers met in Brussels.",
        category="energy_security",
        country="Belgium",
        region="Europe",
        first_seen=to_iso(utcnow()),
        last_seen=to_iso(utcnow()),
        article_count=1,
        significance=0.7,
        confidence="medium",
    )
    repository.upsert_event(event)
    repository.link_event_article(event.id, article.id)
    repository.link_event_article(event.id, article.id)
    stored = repository.get_event(event.id)
    assert stored is not None and stored.title == event.title
    assert len(repository.event_articles(event.id)) == 1
    assert repository.list_events(limit=10)[0].id == event.id

    analysis = AnalysisRecord(
        event_id=event.id,
        kind="event_brief",
        payload={"summary": "A real summary.", "confidence": "medium"},
        model="test-model",
        status="processed",
    )
    repository.save_analysis(analysis)
    fetched = repository.get_analysis(event_id=event.id, kind="event_brief")
    assert fetched is not None
    assert fetched.payload["summary"] == "A real summary."
    # Saving again must update rather than duplicate.
    repository.save_analysis(analysis.model_copy(update={"payload": {"summary": "Updated"}}))
    assert len(repository.list_analyses(kind="event_brief")) == 1
    refreshed = repository.get_analysis(event_id=event.id, kind="event_brief")
    assert refreshed is not None
    assert refreshed.payload["summary"] == "Updated"


def test_reports_archive(repository: Repository, tmp_path: Any) -> None:
    record = ReportRecord(
        id="daily-2026-12-07",
        report_date="2026-12-07",
        kind="daily",
        title="Daily Brief",
        markdown_path=str(tmp_path / "brief.md"),
        html_path=str(tmp_path / "brief.html"),
        pdf_path=str(tmp_path / "brief.pdf"),
        created_at=to_iso(utcnow()),
        stats={"articles": 3, "events": 1},
    )
    repository.save_report(record)
    assert repository.get_report(record.id) is not None
    assert repository.list_reports(kind="daily")[0].id == record.id
    assert repository.list_reports(kind="weekly") == []


def test_health_and_sources(repository: Repository) -> None:
    source = SourceRecord(
        id="test-source",
        name="Test Source",
        category="media",
        type="rss",
        url="https://example.org/feed",
        enabled=True,
    )
    repository.sync_sources([source])
    repository.record_health(
        SourceHealth(source_id="test-source", checked_at=to_iso(utcnow()), status="ok", items=4)
    )
    stored = repository.get_source("test-source")
    assert stored is not None
    assert stored.status == "active"
    assert stored.last_success is not None
    assert repository.recent_health(limit=5)[0]["status"] == "ok"
    repository.record_health(
        SourceHealth(source_id="test-source", checked_at=to_iso(utcnow()), status="error")
    )
    failed_source = repository.get_source("test-source")
    assert failed_source is not None
    assert failed_source.consecutive_failures == 1


def test_pipeline_runs(repository: Repository) -> None:
    repository.start_pipeline_run("run-1")
    repository.finish_pipeline_run(
        "run-1", status="ok", stats={"articles_new": 5, "errors": ["minor"]}
    )
    runs = repository.list_pipeline_runs(limit=5)
    assert runs[0].id == "run-1"
    assert runs[0].status == "ok"
    assert runs[0].stats["articles_new"] == 5


def test_article_enrichment(repository: Repository, article_factory: Any) -> None:
    article = article_factory()
    repository.insert_article(article)
    repository.set_ai_status(article.id, "processed")
    stored_article = repository.get_article(article.id)
    assert stored_article is not None
    assert stored_article.ai_status == "processed"
    repository.update_article_enrichment(
        article.id, topics=["geopolitics"], country="Germany", relevance_score=0.9
    )
    updated = repository.get_article(article.id)
    assert updated is not None
    assert updated.topics == ["geopolitics"]
    assert updated.country == "Germany"


def test_pending_articles_ignores_processed(repository: Repository, article_factory: Any) -> None:
    a1 = article_factory(article_id="p1")
    a2 = article_factory(article_id="p2")
    repository.insert_article(a1)
    repository.insert_article(a2)
    repository.set_ai_status(a1.id, "processed")
    pending = repository.pending_articles(limit=10)
    assert [article.id for article in pending] == ["p2"]
