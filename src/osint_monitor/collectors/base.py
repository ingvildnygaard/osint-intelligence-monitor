"""Shared collector primitives: normalised articles, topic/geo tagging."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.models import Article
from osint_monitor.research.source_registry import SOURCE_METADATA, article_category
from osint_monitor.sources import Source
from osint_monitor.utils import (
    article_id,
    canonical_url,
    parse_datetime,
    sanitize_untrusted_text,
    to_iso,
    utcnow,
)
from osint_monitor.utils.geo import primary_country, region_of

GLOBAL_LABELS = {"Global", "International", "European Union"}


@dataclass
class CollectionResult:
    """Result of collecting one source."""

    source_id: str
    source_name: str
    articles: list[Article] = field(default_factory=list)
    error: str | None = None
    http_status: int | None = None
    latency_ms: int = 0

    @property
    def status(self) -> str:
        if self.error:
            return "error"
        if not self.articles:
            return "empty"
        return "ok"


def relevance_from_topics(topics: list[str]) -> float:
    """Transparent relevance proxy in the 0..1 range."""
    return min(1.0, round(len(topics) / 4.0, 2)) if topics else 0.0


def make_article(
    *,
    source: Source,
    title: str,
    url: str,
    catalog: TopicCatalog,
    summary: str | None = None,
    content: str | None = None,
    published_at: str | None = None,
    author: str | None = None,
    doi: str | None = None,
    journal: str | None = None,
    open_access: bool = False,
    full_text_url: str | None = None,
    raw_metadata: dict[str, Any] | None = None,
    max_content_chars: int = 8000,
) -> Article | None:
    """Build a validated article from collector output."""
    clean_title = sanitize_untrusted_text(title, max_chars=500)
    clean_url = (url or "").strip()
    if not clean_title or not clean_url:
        return None

    clean_summary = sanitize_untrusted_text(summary or "", max_chars=1200) or None
    clean_content = sanitize_untrusted_text(content or "", max_chars=max_content_chars) or None
    text_for_topics = " ".join(filter(None, [clean_title, clean_summary, clean_content]))
    topics = catalog.classify(text_for_topics)

    metadata = SOURCE_METADATA.get(source.id, {})
    default_country = metadata.get("country")
    country, region = primary_country(text_for_topics)
    if country is None and default_country not in GLOBAL_LABELS:
        country = default_country
        region = region_of(country)

    published = to_iso(parse_datetime(published_at)) if published_at else None
    canonical = canonical_url(clean_url)
    source_category = article_category(source)

    return Article(
        id=article_id(source.id, canonical or clean_title, published or ""),
        source_id=source.id,
        source_name=source.name,
        category=source_category,  # type: ignore[arg-type]
        title=clean_title,
        url=clean_url,
        canonical_url=canonical or None,
        author=sanitize_untrusted_text(author or "", max_chars=300) or None,
        published_at=published,
        fetched_at=to_iso(utcnow()),
        summary=clean_summary,
        content=clean_content,
        country=country,
        region=region,
        doi=doi,
        journal=journal,
        open_access=open_access,
        full_text_url=full_text_url,
        topics=topics,
        relevance_score=relevance_from_topics(topics),
        ai_status="pending",
        raw_metadata=raw_metadata or {},
    )


class BaseCollector:
    """Base class for source collectors."""

    def __init__(
        self,
        settings: Settings,
        source: Source,
        catalog: TopicCatalog,
        client: HttpClient,
    ) -> None:
        self.settings = settings
        self.source = source
        self.catalog = catalog
        self.client = client

    def collect(self) -> CollectionResult:  # pragma: no cover - abstract
        raise NotImplementedError
