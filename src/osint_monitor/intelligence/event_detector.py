"""Detect developments (events) from clustered articles."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from osint_monitor.database.models import Article, EventRecord
from osint_monitor.intelligence.event_clustering import (
    ArticleCluster,
    cluster_articles,
    sort_moment,
)
from osint_monitor.utils import content_hash, normalise_title, to_iso, utcnow
from osint_monitor.utils.geo import region_of

OFFICIAL_CATEGORIES = {"government", "institutional"}


@dataclass
class DetectedEvent:
    """An event plus the articles that support it."""

    event: EventRecord
    articles: list[Article]

    @property
    def source_count(self) -> int:
        return len({article.source_id for article in self.articles})

    @property
    def official_share(self) -> float:
        if not self.articles:
            return 0.0
        official = sum(1 for article in self.articles if article.category in OFFICIAL_CATEGORIES)
        return official / len(self.articles)


def _dominant(values: list[str], default: str) -> str:
    clean = [value for value in values if value]
    return Counter(clean).most_common(1)[0][0] if clean else default


def _category(articles: list[Article]) -> str:
    topics = [topic for article in articles for topic in article.topics]
    return _dominant(topics, "unclassified")


def _significance(articles: list[Article]) -> float:
    if not articles:
        return 0.0
    source_count = len({article.source_id for article in articles})
    average_relevance = sum(article.relevance_score for article in articles) / len(articles)
    score = (
        0.35 * min(1.0, math.log2(1 + len(articles)) / 3.0)
        + 0.35 * min(1.0, source_count / 4.0)
        + 0.30 * average_relevance
    )
    return round(min(1.0, score), 3)


def _confidence(articles: list[Article]) -> str:
    source_count = len({article.source_id for article in articles})
    if len(articles) >= 4 and source_count >= 3:
        return "high"
    if len(articles) >= 2 and source_count >= 2:
        return "medium"
    return "low"


def event_from_cluster(cluster: ArticleCluster) -> DetectedEvent:
    representative = cluster.representative
    articles = sorted(cluster.articles, key=sort_moment)
    first_seen = cluster.first_seen or to_iso(utcnow())
    last_seen = cluster.last_seen or first_seen
    countries = [article.country for article in articles if article.country]
    country = _dominant(countries, "") or None
    summary = next(
        (article.summary for article in articles if article.summary and len(article.summary) > 60),
        representative.summary,
    )
    event_id = content_hash(
        "event", min(article.id for article in articles), normalise_title(representative.title)
    )[:32]

    event = EventRecord(
        id=event_id,
        title=representative.title,
        summary=summary,
        category=_category(articles),
        country=country,
        region=region_of(country),
        first_seen=first_seen,
        last_seen=last_seen,
        article_count=len(articles),
        significance=_significance(articles),
        confidence=_confidence(articles),
        is_demo=all(article.is_demo for article in articles),
        created_at=to_iso(utcnow()),
        updated_at=to_iso(utcnow()),
    )
    return DetectedEvent(event=event, articles=articles)


class EventDetector:
    """Turn a stream of articles into ranked developments."""

    def __init__(
        self,
        *,
        min_articles: int = 2,
        threshold: float = 0.28,
        window_hours: int = 96,
    ) -> None:
        self.min_articles = min_articles
        self.threshold = threshold
        self.window_hours = window_hours

    def detect(self, articles: list[Article]) -> list[DetectedEvent]:
        clusters = cluster_articles(
            articles, threshold=self.threshold, window_hours=self.window_hours
        )
        events: list[DetectedEvent] = []
        for cluster in clusters:
            if cluster.size >= self.min_articles:
                events.append(event_from_cluster(cluster))
            elif cluster.size == 1:
                article = cluster.articles[0]
                # A single high-relevance item is still worth surfacing.
                if article.relevance_score >= 0.55:
                    events.append(event_from_cluster(cluster))
        events.sort(key=lambda detected: detected.event.significance, reverse=True)
        return events


def detect_from_articles(
    articles: list[Article],
    *,
    min_articles: int = 2,
) -> list[DetectedEvent]:
    return EventDetector(min_articles=min_articles).detect(articles)
