"""Topic and geographic classification: transparent rules plus optional AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from osint_monitor.config import TopicCatalog
from osint_monitor.database.models import Article
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import SYSTEM_PROMPT, wrap_untrusted
from osint_monitor.intelligence.schemas import ClassificationOutput
from osint_monitor.utils.geo import countries_in


@dataclass
class ClassificationResult:
    output: ClassificationOutput
    method: str  # rule_based | ai
    status: str = "processed"
    error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class Classifier:
    """Classify articles by topic, geography and relevance."""

    def __init__(self, catalog: TopicCatalog, provider: AIProvider | None = None) -> None:
        self.catalog = catalog
        self.provider = provider

    def rule_based(self, article: Article) -> ClassificationResult:
        text = " ".join(
            filter(None, [article.title, article.summary, (article.content or "")[:2500]])
        )
        topics = self.catalog.classify(text, max_topics=3)
        countries = countries_in(text)
        if topics:
            primary = topics[0]
            secondary = topics[1:]
        else:
            primary = "unclassified"
            secondary = []
        relevance = 0.0
        if topics:
            relevance = min(1.0, 0.25 + 0.15 * len(topics))
            if countries:
                relevance = min(1.0, relevance + 0.1)
        output = ClassificationOutput(
            primary_topic=primary,
            secondary_topics=secondary,
            countries=countries[:5],
            relevance_score=relevance,
            rationale="Rule-based keyword classifier; no AI inference used.",
        )
        return ClassificationResult(output=output, method="rule_based")

    def classify(self, article: Article, *, use_ai: bool = False) -> ClassificationResult:
        base = self.rule_based(article)
        if not use_ai or self.provider is None:
            return base
        allowed = ", ".join(f"{topic.id} ({topic.label})" for topic in self.catalog.topics)
        prompt = (
            "Classify the following source into the provided topic taxonomy and identify "
            "the countries it substantively concerns.\n"
            f"Allowed topic ids: {allowed}\n"
            "relevance_score is 0..1 for an intelligence platform focused on geopolitics, "
            "political economy, security and institutions.\n\n"
            + wrap_untrusted(
                f"{article.title}\n\n{article.summary or ''}\n\n{(article.content or '')[:3000]}",
                label=article.source_name,
            )
        )
        try:
            output = self.provider.generate_structured(
                prompt, ClassificationOutput, system=SYSTEM_PROMPT
            )
        except Exception as exc:
            return ClassificationResult(
                output=base.output,
                method="rule_based",
                status="failed",
                error=str(exc),
            )
        if output.primary_topic not in self.catalog.ids:
            return ClassificationResult(
                output=base.output,
                method="rule_based",
                status="failed",
                error=f"AI returned unknown topic {output.primary_topic!r}",
            )
        return ClassificationResult(output=output, method="ai")

    def apply_to_article(self, article: Article, *, use_ai: bool = False) -> ClassificationResult:
        result = self.classify(article, use_ai=use_ai)
        output = result.output
        topics = [output.primary_topic, *output.secondary_topics]
        topics = [topic for topic in topics if topic in self.catalog.ids]
        article.topics = topics
        article.relevance_score = output.relevance_score
        if output.countries:
            article.country = output.countries[0]
        return result
