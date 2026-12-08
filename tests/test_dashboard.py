"""Dashboard data and page import tests (no live browser required)."""

from __future__ import annotations

import importlib
from typing import Any

import pytest

from osint_monitor.config import Settings
from osint_monitor.dashboard.data import DashboardData
from osint_monitor.database.repository import Repository

PAGE_MODULES = [
    "overview",
    "news_monitor",
    "academic_monitor",
    "political_monitor",
    "economic_monitor",
    "security_monitor",
    "geopolitical_monitor",
    "event_analysis",
    "trend_analysis",
    "daily_reports",
    "search_research",
    "data_explorer",
    "system_health",
]


def test_every_dashboard_page_imports() -> None:
    for name in PAGE_MODULES:
        module = importlib.import_module(f"osint_monitor.dashboard.{name}")
        assert callable(module.render)
    from osint_monitor.dashboard.app import PAGES

    assert len(PAGES) == 13


def test_dashboard_data_frames(
    settings: Settings,
    repository: Repository,
    article_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository.insert_article(article_factory())
    monkeypatch.setattr("osint_monitor.dashboard.data.build_ai_provider", lambda _s: None)
    data = DashboardData(settings, repository=repository)
    assert data.stats()["total_articles"] == 1
    assert not data.has_demo_data()
    assert "energy_security" in data.topic_options()

    frame = data.article_frame(data.articles(days=2, limit=10))
    assert list(frame.columns)[:5] == [
        "title",
        "url",
        "source",
        "category",
        "published",
    ]
    assert frame.iloc[0]["title"]

    assert data.country_distribution(days=2).iloc[0]["country"] == "Belgium"
    volume = data.daily_volume(days=2)
    assert not volume.empty
    assert str(volume["day"].dtype).startswith("datetime64")
    assert not data.topic_distribution(days=2).empty
    assert data.trend(days=7).total_articles >= 1

    sources = data.source_frame()
    assert len(sources) == 59
    assert "reliability" in sources.columns
    assert data.pipeline_frame().empty
    assert data.report_frame().empty

    ai = data.ai_status()
    assert ai["enabled"] is False
    assert ai["available"] is False


def test_event_bundle_and_article_detail(
    settings: Settings,
    repository: Repository,
    article_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = article_factory()
    repository.insert_article(article)
    repository.add_entities(article.id, [("NATO", "organization")])
    from osint_monitor.database.models import AnalysisRecord, EventRecord
    from osint_monitor.utils import to_iso, utcnow

    event = EventRecord(
        id="event-dash",
        title=article.title,
        summary=article.summary,
        category="energy_security",
        country="Belgium",
        region="Europe",
        first_seen=to_iso(utcnow()),
        last_seen=to_iso(utcnow()),
        article_count=1,
        significance=0.6,
        confidence="medium",
    )
    repository.upsert_event(event)
    repository.link_event_article(event.id, article.id)
    repository.save_analysis(
        AnalysisRecord(
            event_id=event.id,
            kind="event_brief",
            payload={"summary": "Stored brief.", "verified_facts": ["A fact."]},
            status="processed",
        )
    )
    monkeypatch.setattr("osint_monitor.dashboard.data.build_ai_provider", lambda _s: None)
    data = DashboardData(settings, repository=repository)
    bundle = data.event_bundle(event.id)
    assert bundle is not None
    assert bundle["analyses"]["event_brief"]["summary"] == "Stored brief."
    detail = data.article_detail(article.id)
    assert detail is not None
    assert detail["entities"] == [("NATO", "organization")]
    events_frame = data.event_frame(data.events(days=2))
    assert events_frame.iloc[0]["items"] == 1
