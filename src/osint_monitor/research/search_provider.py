"""Pluggable web-search providers (all free, no mandatory API key)."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import feedparser

from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.utils import (
    parse_datetime,
    sanitize_untrusted_text,
    strip_html,
    to_iso,
    utcnow,
)


@dataclass
class SearchQuery:
    """A structured search request."""

    query: str
    exact_phrase: str | None = None
    country: str | None = None
    start_date: str | None = None  # YYYY-MM-DD
    end_date: str | None = None
    category: str | None = None
    limit: int = 25

    def text(self) -> str:
        parts = [self.query.strip()]
        if self.exact_phrase:
            parts.append(f'"{self.exact_phrase.strip()}"')
        if self.country:
            parts.append(self.country)
        return " ".join(part for part in parts if part)


@dataclass
class SearchResult:
    """A normalised search hit from any provider."""

    title: str
    url: str
    provider: str
    snippet: str = ""
    published_at: str | None = None
    source_name: str | None = None
    category: str = "news"
    doi: str | None = None
    authors: str | None = None
    open_access: bool = False
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderOutcome:
    """Per-provider execution status for a search."""

    provider: str
    label: str
    status: str  # ok | error | skipped | no_results
    results: int = 0
    error: str | None = None
    latency_ms: int = 0
    requires_auth: bool = False
    operational: bool = True


class SearchProvider(ABC):
    """Base class for a search backend."""

    id: str = "base"
    label: str = "Base"
    requires_auth: bool = False
    operational: bool = True
    category: str = "web"

    def __init__(self, settings: Settings, client: HttpClient) -> None:
        self.settings = settings
        self.client = client

    @abstractmethod
    def search(self, query: SearchQuery) -> list[SearchResult]:
        """Execute the search."""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "category": self.category,
            "requires_auth": self.requires_auth,
            "operational": self.operational,
        }


class GdeltSearchProvider(SearchProvider):
    """GDELT DOC 2.0: global news search, free and structured."""

    id = "gdelt"
    label = "GDELT News Search"
    category = "news"

    def search(self, query: SearchQuery) -> list[SearchResult]:
        params: dict[str, Any] = {
            "query": query.text(),
            "mode": "artlist",
            "format": "json",
            "maxrecords": min(query.limit, 250),
            "sort": "hybridrel",
        }
        if query.start_date:
            params["startdatetime"] = query.start_date.replace("-", "") + "000000"
        if query.end_date:
            params["enddatetime"] = query.end_date.replace("-", "") + "235959"
        fetch = self.client.get("https://api.gdeltproject.org/api/v2/doc/doc", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"GDELT HTTP {fetch.status_code}")
        try:
            payload = fetch.response.json()
        except json.JSONDecodeError as exc:
            raise RuntimeError("GDELT returned non-JSON (likely rate limited)") from exc
        results: list[SearchResult] = []
        for item in payload.get("articles", [])[: query.limit]:
            results.append(
                SearchResult(
                    title=sanitize_untrusted_text(str(item.get("title", "")), max_chars=400),
                    url=str(item.get("url", "")),
                    provider=self.id,
                    snippet=sanitize_untrusted_text(str(item.get("seendate", "")), max_chars=200),
                    published_at=_gdelt_date(str(item.get("seendate", ""))),
                    source_name=str(item.get("domain", "")) or None,
                    category="news",
                    raw=item,
                )
            )
        return results


class OpenAlexSearchProvider(SearchProvider):
    """OpenAlex workspace search for scholarly literature."""

    id = "openalex"
    label = "OpenAlex"
    category = "academic"

    def search(self, query: SearchQuery) -> list[SearchResult]:
        params: dict[str, Any] = {
            "search": query.text(),
            "per-page": query.limit,
            "sort": "publication_date:desc",
        }
        filters = []
        if query.start_date:
            filters.append(f"from_publication_date:{query.start_date}")
        if query.end_date:
            filters.append(f"to_publication_date:{query.end_date}")
        if filters:
            params["filter"] = ",".join(filters)
        if self.settings.contact_email:
            params["mailto"] = self.settings.contact_email
        fetch = self.client.get("https://api.openalex.org/works", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"OpenAlex HTTP {fetch.status_code}")
        payload = fetch.response.json()
        results: list[SearchResult] = []
        for item in payload.get("results", [])[: query.limit]:
            location = item.get("primary_location") or {}
            journal = (location.get("source") or {}).get("display_name")
            open_access = item.get("open_access") or {}
            authors = [
                authorship.get("author", {}).get("display_name", "")
                for authorship in item.get("authorships", [])
            ]
            doi = str(item.get("doi") or "").removeprefix("https://doi.org/")
            results.append(
                SearchResult(
                    title=str(item.get("title") or ""),
                    url=str(item.get("doi") or item.get("id") or ""),
                    provider=self.id,
                    snippet=_abstract(item.get("abstract_inverted_index")),
                    published_at=item.get("publication_date"),
                    source_name=str(journal) if journal else None,
                    category="academic",
                    doi=doi or None,
                    authors=", ".join(a for a in authors if a) or None,
                    open_access=bool(open_access.get("is_oa")),
                    raw={"id": item.get("id")},
                )
            )
        return results


class CrossrefSearchProvider(SearchProvider):
    """Crossref metadata search."""

    id = "crossref"
    label = "Crossref"
    category = "academic"

    def search(self, query: SearchQuery) -> list[SearchResult]:
        params: dict[str, Any] = {
            "query": query.text(),
            "rows": query.limit,
            "sort": "published",
            "order": "desc",
        }
        filters = []
        if query.start_date:
            filters.append(f"from-pub-date:{query.start_date}")
        if query.end_date:
            filters.append(f"until-pub-date:{query.end_date}")
        if filters:
            params["filter"] = ",".join(filters)
        if self.settings.contact_email:
            params["mailto"] = self.settings.contact_email
        fetch = self.client.get("https://api.crossref.org/works", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"Crossref HTTP {fetch.status_code}")
        payload = fetch.response.json()
        results: list[SearchResult] = []
        for item in (payload.get("message") or {}).get("items", [])[: query.limit]:
            titles = item.get("title") or []
            title = titles[0] if isinstance(titles, list) and titles else ""
            authors = [
                " ".join(filter(None, [a.get("given"), a.get("family")]))
                for a in item.get("author", [])
                if isinstance(a, dict)
            ]
            containers = item.get("container-title") or []
            journal = containers[0] if isinstance(containers, list) and containers else None
            doi = item.get("DOI")
            results.append(
                SearchResult(
                    title=str(title),
                    url=str(item.get("URL") or (f"https://doi.org/{doi}" if doi else "")),
                    provider=self.id,
                    snippet=strip_html(str(item.get("abstract") or ""))[:600],
                    published_at=_crossref_issued(item),
                    source_name=str(journal) if journal else None,
                    category="academic",
                    doi=str(doi) if doi else None,
                    authors=", ".join(a for a in authors if a) or None,
                    raw={"type": item.get("type")},
                )
            )
        return results


class ArxivSearchProvider(SearchProvider):
    """arXiv Atom search for preprints."""

    id = "arxiv"
    label = "arXiv"
    category = "academic"

    def search(self, query: SearchQuery) -> list[SearchResult]:
        params = {
            "search_query": f'all:"{query.text()}"',
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": query.limit,
        }
        fetch = self.client.get("https://export.arxiv.org/api/query", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"arXiv HTTP {fetch.status_code}")
        parsed = feedparser.parse(fetch.response.content)
        results: list[SearchResult] = []
        for entry in parsed.entries[: query.limit]:
            results.append(
                SearchResult(
                    title=str(entry.get("title", "")),
                    url=str(entry.get("link") or entry.get("id") or ""),
                    provider=self.id,
                    snippet=sanitize_untrusted_text(str(entry.get("summary", "")), max_chars=600),
                    published_at=to_iso(parse_datetime(entry.get("published")))
                    if entry.get("published")
                    else None,
                    source_name="arXiv",
                    category="academic",
                    authors=", ".join(
                        str(author.get("name", ""))
                        for author in entry.get("authors", [])
                        if isinstance(author, dict)
                    )
                    or None,
                    open_access=True,
                    raw={},
                )
            )
        return results


class WikipediaSearchProvider(SearchProvider):
    """Wikipedia search for background and context (not a news source)."""

    id = "wikipedia"
    label = "Wikipedia (background)"
    category = "reference"

    def search(self, query: SearchQuery) -> list[SearchResult]:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query.text(),
            "format": "json",
            "utf8": 1,
            "srlimit": min(query.limit, 20),
        }
        fetch = self.client.get("https://en.wikipedia.org/w/api.php", params=params)
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"Wikipedia HTTP {fetch.status_code}")
        payload = fetch.response.json()
        results: list[SearchResult] = []
        for item in payload.get("query", {}).get("search", [])[: query.limit]:
            title = str(item.get("title", ""))
            results.append(
                SearchResult(
                    title=title,
                    url=f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
                    provider=self.id,
                    snippet=sanitize_untrusted_text(
                        strip_html(str(item.get("snippet", ""))), max_chars=400
                    ),
                    published_at=item.get("timestamp"),
                    source_name="Wikipedia",
                    category="reference",
                    raw={},
                )
            )
        return results


class DuckDuckGoSearchProvider(SearchProvider):
    """Best-effort HTML search. Experimental: the endpoint may throttle clients."""

    id = "duckduckgo"
    label = "DuckDuckGo (experimental)"
    category = "web"
    operational = True

    def search(self, query: SearchQuery) -> list[SearchResult]:
        from bs4 import BeautifulSoup

        fetch = self.client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query.text()},
            headers={"Accept": "text/html"},
        )
        if not fetch.ok or fetch.response is None:
            raise RuntimeError(f"DuckDuckGo HTTP {fetch.status_code}")
        soup = BeautifulSoup(fetch.response.text, "lxml")
        results: list[SearchResult] = []
        for block in soup.select(".result"):
            anchor = block.select_one("a.result__a")
            if anchor is None or not anchor.get("href"):
                continue
            href = str(anchor["href"])
            url = _unwrap_ddg(href)
            snippet_node = block.select_one(".result__snippet")
            results.append(
                SearchResult(
                    title=anchor.get_text(" ", strip=True),
                    url=url,
                    provider=self.id,
                    snippet=snippet_node.get_text(" ", strip=True) if snippet_node else "",
                    category="web",
                    raw={},
                )
            )
            if len(results) >= query.limit:
                break
        return results


class LocalCorpusSearchProvider(SearchProvider):
    """Search the platform's own collected corpus."""

    id = "archive"
    label = "Local archive"
    category = "internal"

    def __init__(
        self,
        settings: Settings,
        client: HttpClient,
        *,
        repository: Any | None = None,
    ) -> None:
        super().__init__(settings, client)
        self.repository = repository

    def search(self, query: SearchQuery) -> list[SearchResult]:
        if self.repository is None:
            return []
        articles = self.repository.search_local(query.text(), limit=query.limit)
        return [
            SearchResult(
                title=article.title,
                url=article.url,
                provider=self.id,
                snippet=article.summary or "",
                published_at=article.published_at,
                source_name=article.source_name,
                category=article.category,
                doi=article.doi,
                open_access=article.open_access,
                raw={"article_id": article.id},
            )
            for article in articles
        ]


def build_default_providers(
    settings: Settings,
    client: HttpClient,
    *,
    catalog: TopicCatalog | None = None,
    repository: Any | None = None,
) -> list[SearchProvider]:
    """Return the default provider set. No provider requires authentication."""
    del catalog  # reserved for future provider configuration
    return [
        GdeltSearchProvider(settings, client),
        OpenAlexSearchProvider(settings, client),
        CrossrefSearchProvider(settings, client),
        ArxivSearchProvider(settings, client),
        DuckDuckGoSearchProvider(settings, client),
        WikipediaSearchProvider(settings, client),
        LocalCorpusSearchProvider(settings, client, repository=repository),
    ]


def _gdelt_date(value: str) -> str | None:
    # GDELT uses YYYYMMDDHHMMSS
    if len(value) >= 14 and value[:8].isdigit():
        return (
            f"{value[0:4]}-{value[4:6]}-{value[6:8]}T{value[8:10]}:{value[10:12]}:{value[12:14]}Z"
        )
    return None


def _crossref_issued(item: dict[str, Any]) -> str | None:
    for key in ("published", "issued", "published-print", "published-online"):
        block = item.get(key)
        if isinstance(block, dict):
            parts = block.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list):
                values = parts[0]
                if values:
                    year = f"{values[0]:04d}"
                    month = f"{values[1] if len(values) > 1 else 1:02d}"
                    day = f"{values[2] if len(values) > 2 else 1:02d}"
                    return f"{year}-{month}-{day}"
    return None


def _abstract(index: Any) -> str:
    if not isinstance(index, dict):
        return ""
    positions: dict[int, str] = {}
    for word, spots in index.items():
        if isinstance(spots, list):
            for position in spots:
                if isinstance(position, int):
                    positions[position] = str(word)
    return " ".join(positions[key] for key in sorted(positions))


def _unwrap_ddg(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        params = parse_qs(parsed.query)
        target = params.get("uddg")
        if target:
            return unquote(target[0])
    return href


def now_iso() -> str:
    return to_iso(utcnow())
