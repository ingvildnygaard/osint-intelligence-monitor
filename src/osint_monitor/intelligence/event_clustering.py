"""Event clustering: group publications describing the same development."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from osint_monitor.database.models import Article
from osint_monitor.intelligence.entity_extractor import rule_based_entities
from osint_monitor.utils import jaccard, parse_datetime, title_tokens
from osint_monitor.utils.geo import countries_in


@dataclass
class ArticleCluster:
    """A group of related articles."""

    articles: list[Article] = field(default_factory=list)
    tokens: set[str] = field(default_factory=set)
    entities: set[str] = field(default_factory=set)
    countries: set[str] = field(default_factory=set)
    family: str = "news"

    def add(self, article: Article, article_tokens: set[str], entities: set[str]) -> None:
        self.articles.append(article)
        self.tokens |= article_tokens
        self.entities |= entities
        self.countries |= set(countries_in(f"{article.title} {article.summary or ''}"))

    @property
    def size(self) -> int:
        return len(self.articles)

    @property
    def source_ids(self) -> set[str]:
        return {article.source_id for article in self.articles}

    @property
    def representative(self) -> Article:
        return max(
            self.articles,
            key=lambda article: (len(title_tokens(article.title)), article.relevance_score),
        )

    @property
    def first_seen(self) -> str:
        dates = [
            parse_datetime(article.published_at or article.fetched_at) for article in self.articles
        ]
        moments = [moment for moment in dates if moment is not None]
        return min(moments).isoformat() if moments else ""

    @property
    def last_seen(self) -> str:
        dates = [
            parse_datetime(article.published_at or article.fetched_at) for article in self.articles
        ]
        moments = [moment for moment in dates if moment is not None]
        return max(moments).isoformat() if moments else ""


def article_family(article: Article) -> str:
    return "academic" if article.category == "academic" else "news"


def sort_moment(article: Article) -> datetime:
    """Datetime used for ordering; never ``None`` so sorting is total."""
    return parse_datetime(article.published_at or article.fetched_at) or datetime(
        1970, 1, 1, tzinfo=UTC
    )


def _article_entities(article: Article) -> set[str]:
    text = f"{article.title} {article.summary or ''}"
    return {entity.name for entity in rule_based_entities(text, limit=10)}


def _within_window(left: Article, right: Article, window_hours: int) -> bool:
    left_dt = parse_datetime(left.published_at or left.fetched_at)
    right_dt = parse_datetime(right.published_at or right.fetched_at)
    if left_dt is None or right_dt is None:
        return True
    return abs(left_dt - right_dt) <= timedelta(hours=window_hours)


def similarity(
    article: Article,
    tokens: set[str],
    entities: set[str],
    countries: set[str],
    cluster: ArticleCluster,
) -> float:
    """Weighted similarity between an article and a cluster."""
    title_score = jaccard(tokens, cluster.tokens)
    entity_score = jaccard(entities, cluster.entities)
    country_score = 0.1 if countries & cluster.countries else 0.0
    return 0.65 * title_score + 0.25 * entity_score + country_score


def cluster_articles(
    articles: list[Article],
    *,
    threshold: float = 0.28,
    window_hours: int = 96,
) -> list[ArticleCluster]:
    """Greedy clustering by title similarity, entities, geography and time."""
    ordered = sorted(articles, key=sort_moment)
    clusters: list[ArticleCluster] = []
    for article in ordered:
        tokens = title_tokens(article.title)
        if len(tokens) < 2:
            continue
        entities = _article_entities(article)
        countries = set(countries_in(f"{article.title} {article.summary or ''}"))
        family = article_family(article)

        best: ArticleCluster | None = None
        best_score = 0.0
        for cluster in clusters:
            if cluster.family != family:
                continue
            if not all(_within_window(article, other, window_hours) for other in cluster.articles):
                continue
            score = similarity(article, tokens, entities, countries, cluster)
            if score > best_score:
                best = cluster
                best_score = score

        if best is not None and best_score >= threshold:
            best.add(article, tokens, entities)
        else:
            cluster = ArticleCluster(family=family)
            cluster.add(article, tokens, entities)
            clusters.append(cluster)

    clusters.sort(key=lambda cluster: (-cluster.size, cluster.first_seen))
    return clusters
