"""Research/search-provider tests with mocked HTTP responders."""

from __future__ import annotations

from typing import Any

import httpx

from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.repository import Repository
from osint_monitor.research.article_extractor import ArticleExtractor
from osint_monitor.research.research_orchestrator import ResearchOrchestrator
from osint_monitor.research.search_provider import (
    ArxivSearchProvider,
    CrossrefSearchProvider,
    DuckDuckGoSearchProvider,
    GdeltSearchProvider,
    OpenAlexSearchProvider,
    ProviderOutcome,
    SearchProvider,
    SearchQuery,
    SearchResult,
    WikipediaSearchProvider,
)
from osint_monitor.research.web_search import WebSearchService

GDELT_PAYLOAD = {
    "articles": [
        {
            "title": "Leaders meet over energy security",
            "url": "https://news.example.org/energy",
            "seendate": "20261207063000",
            "domain": "news.example.org",
        }
    ]
}

OPENALEX_PAYLOAD = {
    "results": [
        {
            "title": "Energy security after the crisis",
            "doi": "https://doi.org/10.1234/example",
            "publication_date": "2026-12-01",
            "primary_location": {"source": {"display_name": "Journal of Energy"}},
            "open_access": {"is_oa": True},
            "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
            "abstract_inverted_index": {"Energy": [0], "security": [1], "matters": [2]},
            "id": "https://openalex.org/W1",
        }
    ]
}

CROSSREF_PAYLOAD = {
    "message": {
        "items": [
            {
                "title": ["Trade and supply chains"],
                "DOI": "10.5555/trade",
                "URL": "https://doi.org/10.5555/trade",
                "container-title": ["World Economy"],
                "issued": {"date-parts": [[2026, 11, 30]]},
                "author": [{"given": "Grace", "family": "Hopper"}],
                "abstract": "<jats:p>An abstract.</jats:p>",
                "type": "journal-article",
            }
        ]
    }
}

ARXIV_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
 <title>arXiv Query</title>
 <entry>
  <id>http://arxiv.org/abs/2612.00001v1</id>
  <title>Conflict forecasting with machine learning</title>
  <summary>We study conflict forecasting.</summary>
  <published>2026-12-06T12:00:00Z</published>
  <link href="http://arxiv.org/abs/2612.00001v1"/>
  <author><name>Alan Turing</name></author>
 </entry>
</feed>
"""

WIKIPEDIA_PAYLOAD = {
    "query": {"search": [{"title": "Energy security", "snippet": "<b>Energy</b> security"}]}
}

DDG_HTML = """
<html><body>
<div class="result">
  <a class="result__a" href="https://example.org/story">Example story about geopolitics</a>
  <a class="result__snippet">A snippet.</a>
</div>
</body></html>
"""


def test_gdelt_provider(settings: Settings, fake_client: Any) -> None:
    provider = GdeltSearchProvider(settings, fake_client({"api.gdeltproject.org": GDELT_PAYLOAD}))
    results = provider.search(SearchQuery(query="energy", limit=5))
    assert len(results) == 1
    assert results[0].url == "https://news.example.org/energy"
    assert results[0].published_at == "2026-12-07T06:30:00Z"


def test_openalex_provider(settings: Settings, fake_client: Any) -> None:
    provider = OpenAlexSearchProvider(settings, fake_client({"api.openalex.org": OPENALEX_PAYLOAD}))
    results = provider.search(SearchQuery(query="energy", limit=5))
    assert results[0].doi == "10.1234/example"
    assert results[0].open_access is True
    assert results[0].authors == "Ada Lovelace"
    assert "Energy security matters" in (results[0].snippet or "")


def test_crossref_provider(settings: Settings, fake_client: Any) -> None:
    provider = CrossrefSearchProvider(settings, fake_client({"api.crossref.org": CROSSREF_PAYLOAD}))
    results = provider.search(SearchQuery(query="trade", limit=5))
    assert results[0].doi == "10.5555/trade"
    assert results[0].published_at == "2026-11-30"
    assert results[0].source_name == "World Economy"


def test_arxiv_provider(settings: Settings, fake_client: Any) -> None:
    provider = ArxivSearchProvider(settings, fake_client({"export.arxiv.org": ARXIV_XML}))
    results = provider.search(SearchQuery(query="conflict", limit=5))
    assert results[0].title == "Conflict forecasting with machine learning"
    assert results[0].open_access is True
    assert (results[0].published_at or "").startswith("2026-12-06")


def test_wikipedia_provider(settings: Settings, fake_client: Any) -> None:
    provider = WikipediaSearchProvider(
        settings, fake_client({"en.wikipedia.org": WIKIPEDIA_PAYLOAD})
    )
    results = provider.search(SearchQuery(query="energy", limit=5))
    assert results[0].url == "https://en.wikipedia.org/wiki/Energy_security"
    assert results[0].category == "reference"


def test_duckduckgo_provider(settings: Settings, fake_client: Any) -> None:
    provider = DuckDuckGoSearchProvider(settings, fake_client({"html.duckduckgo.com": DDG_HTML}))
    results = provider.search(SearchQuery(query="geopolitics", limit=5))
    assert results[0].url == "https://example.org/story"
    assert results[0].title == "Example story about geopolitics"


class StaticProvider(SearchProvider):
    """Test provider returning fixed results or raising an error."""

    def __init__(
        self,
        settings: Settings,
        client: Any,
        *,
        provider_id: str,
        results: list[SearchResult],
        error: Exception | None = None,
    ) -> None:
        super().__init__(settings, client)
        self.id = provider_id
        self.label = provider_id.title()
        self._results = results
        self._error = error

    def search(self, query: SearchQuery) -> list[SearchResult]:
        if self._error is not None:
            raise self._error
        return self._results


def test_web_search_merges_and_deduplicates(settings: Settings, fake_client: Any) -> None:
    client = fake_client({})
    duplicate = SearchResult(
        title="Same story",
        url="https://example.org/story?utm_source=a",
        provider="one",
        category="news",
    )
    duplicate_other = SearchResult(
        title="Same story",
        url="https://example.org/story",
        provider="two",
        category="news",
    )
    unique = SearchResult(
        title="Different story",
        url="https://example.org/other",
        provider="two",
        category="news",
    )
    providers: list[SearchProvider] = [
        StaticProvider(settings, client, provider_id="one", results=[duplicate]),
        StaticProvider(
            settings,
            client,
            provider_id="two",
            results=[duplicate_other, unique],
        ),
        StaticProvider(
            settings,
            client,
            provider_id="broken",
            results=[],
            error=RuntimeError("provider down"),
        ),
    ]
    service = WebSearchService(settings, client=client, providers=providers)
    response = service.search(SearchQuery(query="test", limit=10))
    assert len(response.results) == 2
    statuses = {outcome.provider: outcome.status for outcome in response.outcomes}
    assert statuses == {"one": "ok", "two": "ok", "broken": "error"}
    assert response.errors and "provider down" in response.errors[0]


def test_orchestrator_stores_and_attributes_results(
    settings: Settings,
    catalog: TopicCatalog,
    repository: Repository,
    fake_client: Any,
) -> None:
    client = fake_client({})
    result = SearchResult(
        title="NATO ministers discuss energy security",
        url="https://news.example.org/nato-energy",
        provider="test",
        source_name="Example News",
        snippet="NATO ministers met in Brussels to discuss energy security.",
        published_at="2026-12-07T06:00:00Z",
        category="news",
        authors="Test Author",
    )
    providers: list[SearchProvider] = [
        StaticProvider(settings, client, provider_id="test", results=[result])
    ]
    service = WebSearchService(settings, client=client, providers=providers)
    orchestrator = ResearchOrchestrator(
        settings, catalog, repository, search=service, extractor=None
    )
    outcome = orchestrator.search_and_store(SearchQuery(query="NATO", limit=5))
    assert outcome.found == 1
    assert outcome.inserted == 1
    stored = repository.list_articles(search="NATO")
    assert stored and stored[0].source_name == "Example News"
    assert stored[0].url == "https://news.example.org/nato-energy"
    assert stored[0].raw_metadata["search_provider"] == "test"
    # Running again must deduplicate.
    assert orchestrator.search_and_store(SearchQuery(query="NATO", limit=5)).inserted == 0


def test_extractor_refuses_private_and_disabled(settings: Settings, fake_client: Any) -> None:
    extractor = ArticleExtractor(settings, client=fake_client({}))
    blocked = extractor.extract("file:///etc/passwd")
    assert blocked.error and "refused" in blocked.error
    settings.web_extraction_enabled = False
    disabled = extractor.extract("https://example.org/story")
    assert disabled.error == "web extraction disabled in settings"


def test_extractor_obeys_robots_txt(settings: Settings, fake_client: Any) -> None:
    robots = b"User-agent: *\nDisallow: /private\n"
    page = (
        "<html><head><title>Public</title></head><body><article>"
        + "".join(
            f"<p>Paragraph {index} explains the public policy background "
            "and evidence in detail.</p>"
            for index in range(12)
        )
        + "</article></body></html>"
    )
    client = fake_client(
        {
            "robots.txt": robots,
            "example.org/private": httpx.Response(
                200, text=page, headers={"content-type": "text/html"}
            ),
            "example.org/public": httpx.Response(
                200, text=page, headers={"content-type": "text/html"}
            ),
        }
    )
    extractor = ArticleExtractor(settings, client=client)
    denied = extractor.extract("https://example.org/private/story")
    assert denied.blocked_by_robots is True
    allowed = extractor.extract("https://example.org/public/story")
    assert allowed.blocked_by_robots is False
    assert allowed.text


def test_provider_outcome_shape() -> None:
    outcome = ProviderOutcome(provider="x", label="X", status="ok", results=3)
    assert outcome.results == 3
    assert outcome.operational is True
