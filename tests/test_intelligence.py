"""Intelligence-layer tests: schemas, rules, clustering, AI error handling, pipeline."""

from __future__ import annotations

import json
from typing import Any

import pytest

from osint_monitor.collectors.base import CollectionResult
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.ai_provider import (
    AIProvider,
    AIResponse,
    AISchemaError,
    AIUnavailable,
    parse_structured,
)
from osint_monitor.intelligence.classifier import Classifier
from osint_monitor.intelligence.confidence_assessment import ConfidenceAssessor
from osint_monitor.intelligence.entity_extractor import EntityExtractor, rule_based_entities
from osint_monitor.intelligence.event_clustering import cluster_articles
from osint_monitor.intelligence.event_detector import EventDetector
from osint_monitor.intelligence.implications import ImplicationEngine
from osint_monitor.intelligence.pipeline import IntelligencePipeline
from osint_monitor.intelligence.schemas import (
    ClassificationOutput,
    ConfidenceOutput,
    SummaryOutput,
)
from osint_monitor.intelligence.summarizer import Summarizer
from osint_monitor.intelligence.trend_analysis import TrendAnalyzer


class FakeProvider(AIProvider):
    """Provider that returns canned text, optionally raising."""

    id = "fake"
    label = "Fake"

    def __init__(
        self,
        settings: Settings,
        text: str = "{}",
        *,
        error: Exception | None = None,
    ) -> None:
        super().__init__(settings)
        self.text = text
        self.error = error
        self.prompts: list[str] = []

    @property
    def model(self) -> str:
        return "fake-model"

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AIResponse:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return AIResponse(text=self.text, model=self.model, latency_ms=1)


def test_parse_structured_accepts_fences_and_nested_json() -> None:
    text = 'Here is the result:\n```json\n{"summary": "A summary.", "key_points": []}'
    text += "\n```\nThanks."
    parsed = parse_structured(text, SummaryOutput)
    assert parsed.summary == "A summary."


def test_parse_structured_rejects_invalid_json() -> None:
    with pytest.raises(AISchemaError):
        parse_structured("not json", SummaryOutput)
    with pytest.raises(AISchemaError):
        parse_structured('{"summary": "x",}', SummaryOutput)


def test_schema_clamps_scores() -> None:
    output = ClassificationOutput(primary_topic="energy_security", relevance_score=9)
    assert output.relevance_score == 1.0
    assert ConfidenceOutput(score=-2).score == 0.0


def test_rule_based_classifier_is_transparent(catalog: TopicCatalog, article_factory: Any) -> None:
    article = article_factory(
        title="Gas pipeline sabotage raises energy security concerns",
        summary="Ministers discussed gas supply and pipeline security in Belgium.",
    )
    result = Classifier(catalog).rule_based(article)
    assert result.method == "rule_based"
    assert result.output.primary_topic in catalog.ids
    assert result.output.relevance_score > 0
    assert "Belgium" in result.output.countries


def test_ai_classifier_uses_validated_output(
    settings: Settings, catalog: TopicCatalog, article_factory: Any
) -> None:
    payload = {
        "primary_topic": "energy_security",
        "secondary_topics": ["geopolitics"],
        "countries": ["Belgium"],
        "relevance_score": 0.8,
        "rationale": "Gas supply is an energy-security issue.",
    }
    provider = FakeProvider(settings, json.dumps(payload))
    result = Classifier(catalog, provider).classify(article_factory(), use_ai=True)
    assert result.method == "ai"
    assert result.output.primary_topic == "energy_security"


def test_ai_classifier_falls_back_with_explicit_failure(
    settings: Settings, catalog: TopicCatalog, article_factory: Any
) -> None:
    provider = FakeProvider(settings, error=AIUnavailable("offline"))
    result = Classifier(catalog, provider).classify(article_factory(), use_ai=True)
    assert result.method == "rule_based"
    assert result.status == "failed"
    assert "offline" in (result.error or "")


def test_rule_based_entities() -> None:
    entities = rule_based_entities("NATO and the European Commission met Angela Merkel in Germany.")
    names = {entity.name for entity in entities}
    assert "NATO" in names
    assert "Germany" in names
    assert any(entity.type == "organization" for entity in entities)


def test_entity_extractor_ai_failure_keeps_baseline(
    settings: Settings, article_factory: Any
) -> None:
    provider = FakeProvider(settings, error=AIUnavailable("timeout"))
    result = EntityExtractor(provider).extract_article(article_factory(), use_ai=True)
    assert result.status == "failed"
    assert result.method == "rule_based"
    assert result.entities


def test_clustering_and_event_detection(article_factory: Any) -> None:
    a1 = article_factory(
        article_id="c1",
        source_id="s1",
        title="Energy security talks resume in Brussels",
    )
    a2 = article_factory(
        article_id="c2",
        source_id="s2",
        title="Brussels energy security talks resume",
        url="https://example.net/story",
    )
    a3 = article_factory(
        article_id="c3",
        source_id="s3",
        title="Unrelated election result announced in France",
        url="https://example.net/election",
        topics=["political_development"],
        country="France",
        relevance_score=0.2,
    )
    clusters = cluster_articles([a1, a2, a3])
    sizes = sorted(cluster.size for cluster in clusters)
    assert sizes[-1] >= 2
    events = EventDetector(min_articles=2).detect([a1, a2, a3])
    assert len(events) == 1
    assert events[0].source_count == 2
    assert events[0].event.confidence == "medium"
    assert events[0].event.article_count == 2


def test_confidence_assessor_scores_multiple_sources(article_factory: Any) -> None:
    articles = [
        article_factory(
            article_id=f"conf-{index}",
            source_id=f"source-{index}",
            source_name=f"Source {index}",
            category="government" if index == 0 else "news",
            title=f"Energy security development {index}",
            url=f"https://example.org/{index}",
            relevance_score=0.9,
        )
        for index in range(4)
    ]
    event = EventDetector().detect(articles)[0].event
    assessment = ConfidenceAssessor().assess(event, articles)
    assert assessment.output.level in {"medium", "high"}
    assert assessment.output.score >= 0.5
    assert "reporting strength" in assessment.output.rationale


def test_implication_fallback_is_labelled(article_factory: Any) -> None:
    articles = [article_factory(), article_factory(article_id="b", source_id="b")]
    event = EventDetector().detect(articles)[0].event
    assessment = ImplicationEngine(None).assess(event, articles)
    assert assessment.method == "rule_based"
    assert assessment.status == "processed"
    assert assessment.output.implications
    assert "no AI inference" in (assessment.extra or {}).get("note", "")


def test_summarizer_success_and_failure(settings: Settings, article_factory: Any) -> None:
    payload = {
        "summary": "Ministers met to discuss gas supply.",
        "key_points": ["Talks resumed"],
        "confidence": "medium",
        "caveats": [],
    }
    success = Summarizer(FakeProvider(settings, json.dumps(payload))).summarize_article(
        article_factory()
    )
    assert success.status == "processed"
    assert success.payload["summary"].startswith("Ministers")

    failure = Summarizer(
        FakeProvider(settings, error=AIUnavailable("model missing"))
    ).summarize_article(article_factory())
    assert failure.status == "failed"
    assert failure.payload == {}
    assert "model missing" in (failure.error or "")

    skipped = Summarizer(None).summarize_article(article_factory())
    assert skipped.status == "skipped"


def test_summarizer_skips_empty_text(settings: Settings, article_factory: Any) -> None:
    article = article_factory(content="", summary=None)
    result = Summarizer(FakeProvider(settings, "{}")).summarize_article(article)
    assert result.status == "skipped"


def test_trend_analysis(
    repository: Repository, catalog: TopicCatalog, article_factory: Any
) -> None:
    for index in range(3):
        repository.insert_article(
            article_factory(
                article_id=f"trend-{index}",
                title=f"Energy security update {index}",
                url=f"https://example.org/trend/{index}",
            )
        )
    report = TrendAnalyzer(repository, catalog).analyze(days=14, baseline_days=14)
    assert report.total_articles == 3
    assert report.topic_counts.get("energy_security") == 3
    assert report.method == "rule_based"
    assert report.signals


def test_pipeline_persists_and_clusters(
    settings: Settings,
    repository: Repository,
    catalog: TopicCatalog,
    article_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a1 = article_factory(article_id="pipe-1", source_id="s1")
    a2 = article_factory(
        article_id="pipe-2",
        source_id="s2",
        url="https://example.net/pipe",
        title="Brussels energy security talks resume",
    )
    results = [
        CollectionResult(
            source_id="s1",
            source_name="Source One",
            articles=[a1],
            latency_ms=1,
        ),
        CollectionResult(
            source_id="s2",
            source_name="Source Two",
            articles=[a2],
            latency_ms=1,
        ),
    ]

    def fake_collect_all(*args: Any, **kwargs: Any) -> list[CollectionResult]:
        return results

    monkeypatch.setattr("osint_monitor.intelligence.pipeline.collect_all", fake_collect_all)
    pipeline = IntelligencePipeline(settings, repository=repository, catalog=catalog)
    stats = pipeline.run(include_academic=False, use_ai=False)
    assert stats.articles_new == 2
    assert stats.events_detected == 1
    assert repository.count_articles() == 2
    assert repository.list_events(limit=10)
    assert stats.run_id
    assert stats.finished_at
