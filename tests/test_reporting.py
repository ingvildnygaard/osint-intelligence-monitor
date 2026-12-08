"""Reporting and export tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.models import AnalysisRecord
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.event_detector import EventDetector
from osint_monitor.reporting.daily_report import DailyReportGenerator
from osint_monitor.reporting.report_templates import markdown_to_html
from osint_monitor.reporting.weekly_report import WeeklyReportGenerator

SECTIONS = [
    "Executive Summary",
    "Key Intelligence Developments",
    "Political Assessment",
    "Economic Assessment",
    "Security Assessment",
    "Geopolitical Developments",
    "Academic and Strategic Research",
    "Regional Assessments",
    "Emerging Trends",
    "Risk Indicators",
    "Potential Implications",
    "Outlook",
    "Alternative Scenarios",
    "Information Gaps",
    "Sources and References",
]


def _seed(repository: Repository, article_factory: Any) -> None:
    articles = [
        article_factory(
            article_id="report-1",
            source_id="s1",
            source_name="Source One",
            title="Energy security talks resume in Brussels",
        ),
        article_factory(
            article_id="report-2",
            source_id="s2",
            source_name="Source Two",
            title="Brussels energy security talks resume",
            url="https://example.net/report-2",
        ),
        article_factory(
            article_id="report-3",
            source_id="s3",
            source_name="Academic Source",
            category="academic",
            title="Energy security research",
            url="https://example.net/report-3",
            doi="10.1234/test",
            journal="Energy Journal",
            open_access=True,
            topics=["energy_security"],
        ),
    ]
    for article in articles:
        repository.insert_article(article)
    detected = EventDetector(min_articles=2).detect(articles[:2])
    event = detected[0].event
    repository.upsert_event(event)
    for article in detected[0].articles:
        repository.link_event_article(event.id, article.id)
    repository.save_analysis(
        AnalysisRecord(
            event_id=event.id,
            kind="event_brief",
            payload={
                "summary": "Ministers met in Brussels to discuss gas supply security.",
                "what_happened": "A meeting on gas supply security took place.",
                "who_is_involved": "Energy ministers.",
                "where": "Brussels, Belgium.",
                "when": "December 2026.",
                "why_it_matters": "Gas supply affects energy security.",
                "what_changed": "Talks resumed.",
                "potential_implications": "Further coordination may follow.",
                "what_to_monitor": "Follow-up ministerial statements.",
                "category": "energy_security",
                "verified_facts": ["Ministers met."],
                "reported_claims": ["Talks resumed."],
                "analytical_judgments": ["Coordination may increase."],
                "alternative_explanations": ["The meeting may be routine."],
                "information_gaps": ["No official communique collected."],
                "confidence": "medium",
            },
            model="test-model",
            status="processed",
        )
    )
    repository.save_analysis(
        AnalysisRecord(
            event_id=event.id,
            kind="implications",
            payload={
                "implications": ["Coordination among ministers may increase."],
                "risks": ["Supply disruption remains possible."],
                "opportunities": [],
                "watch_items": ["Ministerial follow-up statements."],
                "confidence": "medium",
            },
            model="test-model",
            status="processed",
        )
    )
    repository.save_analysis(
        AnalysisRecord(
            event_id=event.id,
            kind="confidence",
            payload={
                "level": "medium",
                "score": 0.6,
                "rationale": "Two independent sources.",
                "evidence_strength": "2 independent sources",
                "information_gaps": ["No official source."],
            },
            status="processed",
        )
    )


def test_daily_report_contains_required_sections_and_exports(
    settings: Settings, repository: Repository, catalog: TopicCatalog, article_factory: Any
) -> None:
    _seed(repository, article_factory)
    bundle = DailyReportGenerator(settings, repository, catalog).generate()
    markdown = bundle.document.markdown
    for section in SECTIONS:
        assert section in markdown, section
    assert "https://example.org/report-1" in markdown
    assert "AI-generated analysis validated against a structured schema" in markdown
    assert "Analytical judgment" in markdown
    assert "No AI" not in markdown.split("## 2.")[1][:400]  # a real AI summary is present

    for key in ("markdown_path", "html_path", "pdf_path"):
        path = Path(bundle.paths[key])
        assert path.is_file(), key
        assert path.stat().st_size > 0, key
    assert Path(bundle.paths["pdf_path"]).read_bytes().startswith(b"%PDF")
    html = Path(bundle.paths["html_path"]).read_text(encoding="utf-8")
    assert "osint" in html.lower()
    assert "Sources and References" in html

    record = repository.get_report(bundle.record.id)
    assert record is not None
    assert record.stats["articles"] == 3
    assert record.markdown_path == bundle.paths["markdown_path"]


def test_report_without_data_is_explicit_not_fabricated(
    settings: Settings, repository: Repository, catalog: TopicCatalog
) -> None:
    bundle = DailyReportGenerator(settings, repository, catalog).generate()
    markdown = bundle.document.markdown
    assert "Insufficient information" in markdown
    assert "No collected information in the reporting period" in markdown
    assert "No public material was collected" in markdown
    assert Path(bundle.paths["pdf_path"]).is_file()


def test_weekly_report(
    settings: Settings, repository: Repository, catalog: TopicCatalog, article_factory: Any
) -> None:
    _seed(repository, article_factory)
    bundle = WeeklyReportGenerator(settings, repository, catalog).generate()
    assert bundle.record.kind == "weekly"
    assert "Weekly Intelligence Assessment" in bundle.document.title
    assert bundle.record.markdown_path is not None


def test_markdown_to_html_escapes_titles() -> None:
    rendered = markdown_to_html("# Hello\n\nBody text.", title="<script>x</script>")
    assert "<script>x</script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "Body text." in rendered
