"""Trend detection over the collected corpus (deterministic, AI optional)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from osint_monitor.config import TopicCatalog
from osint_monitor.database.models import Article
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import SYSTEM_PROMPT
from osint_monitor.intelligence.schemas import TrendOutput
from osint_monitor.utils import parse_datetime, to_date, utcnow


@dataclass
class TrendReport:
    """Deterministic trend metrics with an optional AI narrative."""

    days: int
    total_articles: int
    topic_counts: dict[str, int] = field(default_factory=dict)
    topic_growth: dict[str, float] = field(default_factory=dict)
    daily_counts: list[dict[str, Any]] = field(default_factory=list)
    emerging_entities: list[dict[str, Any]] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)
    method: str = "rule_based"
    ai_narrative: dict[str, Any] | None = None
    ai_error: str | None = None


class TrendAnalyzer:
    """Compare recent activity against a baseline window."""

    def __init__(
        self,
        repository: Repository,
        catalog: TopicCatalog,
        provider: AIProvider | None = None,
    ) -> None:
        self.repository = repository
        self.catalog = catalog
        self.provider = provider

    def analyze(self, *, days: int = 14, baseline_days: int = 14) -> TrendReport:
        now = utcnow()
        recent_start = now - timedelta(days=days)
        baseline_start = recent_start - timedelta(days=baseline_days)
        articles = self.repository.list_articles(limit=5000, include_demo=True)
        recent = [a for a in articles if _moment(a) and _moment(a) >= recent_start]
        baseline = [
            a for a in articles if _moment(a) and baseline_start <= _moment(a) < recent_start
        ]

        recent_topics = _topic_counts(recent)
        baseline_topics = _topic_counts(baseline)
        growth: dict[str, float] = {}
        for topic in set(recent_topics) | set(baseline_topics):
            previous = baseline_topics.get(topic, 0)
            current = recent_topics.get(topic, 0)
            growth[topic] = round((current - previous) / max(previous, 1), 2)

        daily = _daily_counts(recent)
        entities = self._emerging_entities(recent, baseline)
        signals = self._signals(recent_topics, growth, entities, len(recent))

        report = TrendReport(
            days=days,
            total_articles=len(recent),
            topic_counts=recent_topics,
            topic_growth=dict(sorted(growth.items(), key=lambda item: -item[1])),
            daily_counts=daily,
            emerging_entities=entities,
            signals=signals,
        )
        if self.provider is not None and recent:
            report.ai_narrative, report.ai_error = self._narrate(report)
            if report.ai_narrative:
                report.method = "ai_narrative + rule_based_metrics"
        return report

    def _emerging_entities(
        self, recent: list[Article], baseline: list[Article], limit: int = 10
    ) -> list[dict[str, Any]]:
        recent_counts = _entity_counts(recent)
        baseline_counts = _entity_counts(baseline)
        emerging: list[dict[str, Any]] = []
        for name, count in recent_counts.items():
            if count < 2:
                continue
            previous = baseline_counts.get(name, 0)
            if count > previous:
                emerging.append(
                    {
                        "name": name,
                        "recent": count,
                        "baseline": previous,
                        "delta": count - previous,
                    }
                )
        emerging.sort(key=lambda item: (-int(item["delta"]), -int(item["recent"])))
        return emerging[:limit]

    @staticmethod
    def _signals(
        topics: dict[str, int],
        growth: dict[str, float],
        entities: list[dict[str, Any]],
        total: int,
    ) -> list[str]:
        signals: list[str] = []
        if total == 0:
            return ["No articles were collected in the analysis window."]
        top_topics = sorted(topics.items(), key=lambda item: -item[1])[:3]
        for topic, count in top_topics:
            signals.append(f"{topic} appears in {count} collected item(s) in the window.")
        for topic, rate in list(growth.items())[:3]:
            if rate >= 0.5 and topics.get(topic, 0) >= 2:
                signals.append(
                    f"{topic} activity increased {rate * 100:.0f}% versus the baseline window."
                )
        for entity in entities[:3]:
            signals.append(
                f"Entity {entity['name']} appeared {entity['recent']} times "
                f"(baseline {entity['baseline']})."
            )
        return signals

    def _narrate(self, report: TrendReport) -> tuple[dict[str, Any] | None, str | None]:
        if self.provider is None:
            return None, "AI unavailable"
        summary = (
            f"Window: {report.days} days; articles: {report.total_articles}; "
            f"topics: {report.topic_counts}; growth: {report.topic_growth}; "
            f"signals: {report.signals}"
        )
        prompt = (
            "Write a cautious trend assessment for an intelligence analyst using ONLY "
            "these aggregate metrics. Do not invent facts. If the data is thin, say so.\n\n"
            + summary
        )
        try:
            output = self.provider.generate_structured(prompt, TrendOutput, system=SYSTEM_PROMPT)
        except Exception as exc:
            return None, str(exc)
        return output.model_dump(), None


def _moment(article: Article) -> Any:
    return parse_datetime(article.published_at or article.fetched_at)


def _topic_counts(articles: list[Article]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for article in articles:
        if article.topics:
            counts[article.topics[0]] += 1
        else:
            counts["unclassified"] += 1
    return dict(counts.most_common())


def _daily_counts(articles: list[Article]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for article in articles:
        day = to_date(article.published_at or article.fetched_at)
        if day:
            counts[day.isoformat()] += 1
    return [{"day": day, "count": counts[day]} for day in sorted(counts)]


def _entity_counts(articles: list[Article]) -> Counter[str]:
    from osint_monitor.intelligence.entity_extractor import rule_based_entities

    counts: Counter[str] = Counter()
    for article in articles:
        for entity in rule_based_entities(f"{article.title} {article.summary or ''}", limit=10):
            counts[entity.name] += 1
    return counts


def topic_daily_matrix(articles: list[Article], days: int = 14) -> dict[str, dict[str, int]]:
    """Topic -> date -> count matrix used by the dashboard."""
    since = utcnow() - timedelta(days=days)
    matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for article in articles:
        moment = _moment(article)
        if moment is None or moment < since:
            continue
        day = moment.date().isoformat()
        topic = article.topics[0] if article.topics else "unclassified"
        matrix[topic][day] += 1
    return {topic: dict(values) for topic, values in matrix.items()}
