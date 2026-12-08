"""High-level research orchestration: search, extract, normalise and store."""

from __future__ import annotations

from dataclasses import dataclass, field

from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.models import Article
from osint_monitor.database.repository import Repository
from osint_monitor.research.article_extractor import ArticleExtractor
from osint_monitor.research.search_provider import (
    ProviderOutcome,
    SearchQuery,
    SearchResult,
)
from osint_monitor.research.web_search import SearchResponse, WebSearchService
from osint_monitor.utils import article_id, canonical_url, to_iso, utcnow
from osint_monitor.utils.geo import countries_in, primary_country

_SEARCH_CATEGORY_MAP = {
    "academic": "academic",
    "news": "news",
    "web": "web",
    "reference": "reference",
}


@dataclass
class ResearchOutcome:
    """Result of a research run."""

    query: SearchQuery
    found: int = 0
    inserted: int = 0
    extracted: int = 0
    articles: list[Article] = field(default_factory=list)
    outcomes: list[ProviderOutcome] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    ai_available: bool | None = None


def search_result_to_article(result: SearchResult, catalog: TopicCatalog) -> Article | None:
    """Convert a provider search hit into a validated article."""
    title = (result.title or "").strip()
    url = (result.url or "").strip()
    if not title or not url:
        return None
    category = _SEARCH_CATEGORY_MAP.get(result.category, "news")
    text = " ".join(filter(None, [title, result.snippet]))
    country = countries_in(text)
    primary, region = primary_country(text)
    canonical = canonical_url(url)
    return Article(
        id=article_id(f"search-{result.provider}", canonical or title, result.published_at or ""),
        source_id=f"search-{result.provider}",
        source_name=result.source_name or f"{result.provider} search",
        category=category,  # type: ignore[arg-type]
        title=title,
        url=url,
        canonical_url=canonical or None,
        author=result.authors,
        published_at=result.published_at,
        fetched_at=to_iso(utcnow()),
        summary=result.snippet or None,
        content=result.snippet or None,
        country=country[0] if country else primary,
        region=region,
        doi=result.doi,
        open_access=result.open_access,
        full_text_url=url if result.open_access else None,
        topics=catalog.classify(text),
        relevance_score=min(1.0, len(catalog.classify(text)) / 4.0),
        ai_status="pending",
        raw_metadata={"search_provider": result.provider, "raw": result.raw},
    )


class ResearchOrchestrator:
    """Discover material beyond configured feeds and persist it."""

    def __init__(
        self,
        settings: Settings,
        catalog: TopicCatalog,
        repository: Repository,
        *,
        search: WebSearchService | None = None,
        extractor: ArticleExtractor | None = None,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.repository = repository
        self.search = search or WebSearchService(settings)
        self.extractor = extractor or ArticleExtractor(settings)

    def close(self) -> None:
        self.search.close()
        self.extractor.close()

    def search_and_store(
        self,
        query: SearchQuery,
        *,
        provider_ids: list[str] | None = None,
        extract_top: int = 0,
    ) -> ResearchOutcome:
        response: SearchResponse = self.search.search(query, provider_ids=provider_ids)
        outcome = ResearchOutcome(
            query=query,
            found=len(response.results),
            outcomes=response.outcomes,
            errors=response.errors,
        )
        articles: list[Article] = []
        for result in response.results:
            article = search_result_to_article(result, self.catalog)
            if article is None:
                continue
            if extract_top > 0 and article.category in {"news", "web"} and not article.content:
                extracted = self.extractor.extract(article.url)
                if extracted.text:
                    article.content = extracted.text
                    article.summary = article.summary or extracted.text[:600]
                    if extracted.title and len(extracted.title) > len(article.title):
                        article.title = extracted.title
                    if extracted.author:
                        article.author = extracted.author
                    if extracted.published_at and not article.published_at:
                        article.published_at = extracted.published_at
                    outcome.extracted += 1
                    extract_top -= 1
            if self.repository.insert_article(article):
                outcome.inserted += 1
                articles.append(article)
        outcome.articles = articles
        return outcome

    def research_topic(
        self,
        topic_id: str,
        *,
        days: int = 7,
        limit: int | None = None,
        country: str | None = None,
        provider_ids: list[str] | None = None,
    ) -> ResearchOutcome:
        topic = self.catalog.get(topic_id)
        label = topic.label if topic else topic_id.replace("_", " ")
        query = SearchQuery(
            query=label,
            country=country,
            limit=limit or self.settings.search_max_results,
            start_date=_days_ago(days),
            end_date=utcnow().date().isoformat(),
        )
        return self.search_and_store(
            query,
            provider_ids=provider_ids,
            extract_top=min(3, query.limit),
        )


def _days_ago(days: int) -> str:
    from datetime import timedelta

    return (utcnow() - timedelta(days=days)).date().isoformat()
