"""Academic research collectors: OpenAlex, Crossref and arXiv."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import feedparser

from osint_monitor.collectors.base import CollectionResult, make_article
from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.models import Article
from osint_monitor.sources import Source
from osint_monitor.utils import (
    get_logger,
    parse_datetime,
    sanitize_untrusted_text,
    strip_html,
    to_iso,
    utcnow,
)

DEFAULT_ACADEMIC_TOPICS = [
    "geopolitics",
    "international_relations",
    "defence_security",
    "political_economy",
    "economic",
    "energy_security",
    "cybersecurity",
    "conflict_instability",
]


def _abstract_from_inverted_index(index: Any) -> str:
    if not isinstance(index, dict):
        return ""
    positions: dict[int, str] = {}
    for word, spots in index.items():
        if not isinstance(spots, list):
            continue
        for position in spots:
            if isinstance(position, int):
                positions[position] = str(word)
    return " ".join(positions[key] for key in sorted(positions))


def _join_authors(names: list[str], limit: int = 6) -> str | None:
    clean = [name for name in names if name]
    if not clean:
        return None
    if len(clean) > limit:
        return ", ".join(clean[:limit]) + " et al."
    return ", ".join(clean)


def _crossref_date(item: dict[str, Any]) -> str | None:
    for key in ("published-print", "published-online", "published", "issued", "created"):
        block = item.get(key)
        if isinstance(block, dict):
            parts = block.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list):
                values = parts[0]
                if values:
                    year = values[0]
                    month = values[1] if len(values) > 1 else 1
                    day = values[2] if len(values) > 2 else 1
                    return f"{year:04d}-{month:02d}-{day:02d}"
    return None


class AcademicCollector:
    """Search academic providers for recent publications on configured topics."""

    def __init__(
        self,
        settings: Settings,
        catalog: TopicCatalog,
        client: HttpClient,
        sources: list[Source],
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.client = client
        self.sources = {source.id: source for source in sources}

    def collect(
        self,
        *,
        topic_ids: list[str] | None = None,
        since_days: int = 30,
        per_query: int = 5,
    ) -> list[CollectionResult]:
        topics = topic_ids or DEFAULT_ACADEMIC_TOPICS
        since = to_iso(utcnow() - timedelta(days=since_days))
        since_date = since[:10]
        results: list[CollectionResult] = []

        for source_id, provider in (
            ("openalex", self._openalex),
            ("crossref", self._crossref),
            ("arxiv", self._arxiv),
        ):
            source = self.sources.get(source_id)
            if source is None or not source.enabled:
                continue
            result = CollectionResult(source_id=source.id, source_name=source.name)
            seen: set[str] = set()
            for topic_id in topics:
                topic = self.catalog.get(topic_id)
                query = topic.label if topic else topic_id.replace("_", " ")
                try:
                    articles = provider(source, query, since_date, per_query)
                except Exception as exc:
                    get_logger(__name__).warning(
                        "academic_query_failed",
                        source=source_id,
                        query=query,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    continue
                for article in articles:
                    key = article.doi or article.canonical_url or article.id
                    if key in seen:
                        continue
                    seen.add(key)
                    result.articles.append(article)
            if result.articles:
                result.http_status = 200
            elif result.error is None:
                result.error = "no results"
            results.append(result)
        return results

    # --------------------------------------------------------------- providers
    def _openalex(self, source: Source, query: str, since_date: str, limit: int) -> list[Article]:
        params: dict[str, Any] = {
            "search": query,
            "filter": f"from_publication_date:{since_date}",
            "per-page": limit,
            "sort": "publication_date:desc",
        }
        if self.settings.contact_email:
            params["mailto"] = self.settings.contact_email
        fetch = self.client.get(f"{str(source.url).rstrip('/')}/works", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"OpenAlex HTTP {fetch.status_code}")
        payload = fetch.response.json()
        articles: list[Article] = []
        for item in payload.get("results", [])[:limit]:
            open_access = item.get("open_access") or {}
            authors = [
                authorship.get("author", {}).get("display_name", "")
                for authorship in item.get("authorships", [])
                if isinstance(authorship, dict)
            ]
            location = item.get("primary_location") or {}
            journal = (location.get("source") or {}).get("display_name")
            abstract = _abstract_from_inverted_index(item.get("abstract_inverted_index"))
            doi = item.get("doi")
            if isinstance(doi, str):
                doi = doi.removeprefix("https://doi.org/")
            article = make_article(
                source=source,
                title=str(item.get("title") or item.get("display_name") or ""),
                url=str(item.get("doi") or item.get("id") or ""),
                catalog=self.catalog,
                summary=abstract,
                content=abstract,
                published_at=item.get("publication_date"),
                author=_join_authors(authors),
                doi=str(doi) if doi else None,
                journal=str(journal) if journal else None,
                open_access=bool(open_access.get("is_oa")),
                full_text_url=open_access.get("oa_url"),
                raw_metadata={"provider": "openalex", "cited_by_count": item.get("cited_by_count")},
            )
            if article is not None:
                articles.append(article)
        return articles

    def _crossref(self, source: Source, query: str, since_date: str, limit: int) -> list[Article]:
        params: dict[str, Any] = {
            "query": query,
            "filter": f"from-pub-date:{since_date}",
            "rows": limit,
            "sort": "published",
            "order": "desc",
            "select": (
                "DOI,title,author,container-title,issued,published-print,published-online,"
                "abstract,URL,license,link,type"
            ),
        }
        if self.settings.contact_email:
            params["mailto"] = self.settings.contact_email
        fetch = self.client.get(str(source.url), params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"Crossref HTTP {fetch.status_code}")
        payload = fetch.response.json()
        items = (payload.get("message") or {}).get("items", [])
        articles: list[Article] = []
        for item in items[:limit]:
            titles = item.get("title") or []
            title = titles[0] if isinstance(titles, list) and titles else str(titles)
            authors = [
                " ".join(filter(None, [a.get("given"), a.get("family")]))
                for a in item.get("author", [])
                if isinstance(a, dict)
            ]
            journals = item.get("container-title") or []
            journal = journals[0] if isinstance(journals, list) and journals else None
            licenses = item.get("license") or []
            open_access = any(
                isinstance(licence, dict)
                and "creativecommons" in str(licence.get("URL", "")).lower()
                for licence in licenses
            )
            full_text = None
            for link in item.get("link", []) or []:
                if isinstance(link, dict) and link.get("URL"):
                    full_text = str(link["URL"])
                    break
            abstract = strip_html(str(item.get("abstract") or ""))
            doi = item.get("DOI")
            article = make_article(
                source=source,
                title=str(title),
                url=str(item.get("URL") or (f"https://doi.org/{doi}" if doi else "")),
                catalog=self.catalog,
                summary=abstract,
                content=abstract,
                published_at=_crossref_date(item),
                author=_join_authors(authors),
                doi=str(doi) if doi else None,
                journal=str(journal) if journal else None,
                open_access=open_access,
                full_text_url=full_text,
                raw_metadata={"provider": "crossref", "type": item.get("type")},
            )
            if article is not None:
                articles.append(article)
        return articles

    def _arxiv(self, source: Source, query: str, since_date: str, limit: int) -> list[Article]:
        params = {
            "search_query": f'all:"{query}"',
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": limit,
        }
        fetch = self.client.get(str(source.url), params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"arXiv HTTP {fetch.status_code}")
        parsed = feedparser.parse(fetch.response.content)
        since = parse_datetime(since_date)
        articles: list[Article] = []
        for entry in parsed.entries[:limit]:
            published = parse_datetime(entry.get("published") or entry.get("updated"))
            if since and published and published < since:
                continue
            authors = [
                str(author.get("name", ""))
                for author in entry.get("authors", [])
                if isinstance(author, dict)
            ]
            summary = sanitize_untrusted_text(str(entry.get("summary", "")), max_chars=1500)
            article = make_article(
                source=source,
                title=str(entry.get("title", "")),
                url=str(entry.get("link") or entry.get("id") or ""),
                catalog=self.catalog,
                summary=summary,
                content=summary,
                published_at=entry.get("published") or entry.get("updated"),
                author=_join_authors(authors),
                doi=str(entry.get("arxiv_doi") or entry.get("doi") or "") or None,
                open_access=True,
                full_text_url=str(entry.get("link") or "") or None,
                raw_metadata={"provider": "arxiv"},
            )
            if article is not None:
                articles.append(article)
        return articles
