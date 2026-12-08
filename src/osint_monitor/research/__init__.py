"""Research and web-search layer."""

from osint_monitor.research.article_extractor import (
    ArticleExtractor,
    ExtractedArticle,
    RobotsPolicy,
)
from osint_monitor.research.research_orchestrator import (
    ResearchOrchestrator,
    ResearchOutcome,
    search_result_to_article,
)
from osint_monitor.research.search_provider import (
    ArxivSearchProvider,
    CrossrefSearchProvider,
    DuckDuckGoSearchProvider,
    GdeltSearchProvider,
    LocalCorpusSearchProvider,
    OpenAlexSearchProvider,
    ProviderOutcome,
    SearchProvider,
    SearchQuery,
    SearchResult,
    WikipediaSearchProvider,
    build_default_providers,
)
from osint_monitor.research.source_registry import (
    SOURCE_METADATA,
    SourceRegistry,
    build_registry,
    build_source_record,
)
from osint_monitor.research.web_search import SearchResponse, WebSearchService

__all__ = [
    "SOURCE_METADATA",
    "ArticleExtractor",
    "ArxivSearchProvider",
    "CrossrefSearchProvider",
    "DuckDuckGoSearchProvider",
    "ExtractedArticle",
    "GdeltSearchProvider",
    "LocalCorpusSearchProvider",
    "OpenAlexSearchProvider",
    "ProviderOutcome",
    "ResearchOrchestrator",
    "ResearchOutcome",
    "RobotsPolicy",
    "SearchProvider",
    "SearchQuery",
    "SearchResponse",
    "SearchResult",
    "SourceRegistry",
    "WebSearchService",
    "WikipediaSearchProvider",
    "build_default_providers",
    "build_registry",
    "build_source_record",
    "search_result_to_article",
]
