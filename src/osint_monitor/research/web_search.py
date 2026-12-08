"""Multi-provider web search service with per-provider status reporting."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings
from osint_monitor.research.search_provider import (
    ProviderOutcome,
    SearchProvider,
    SearchQuery,
    SearchResult,
    build_default_providers,
)
from osint_monitor.utils import canonical_url, get_logger


@dataclass
class SearchResponse:
    """Combined results and provider outcomes for one query."""

    query: SearchQuery
    results: list[SearchResult] = field(default_factory=list)
    outcomes: list[ProviderOutcome] = field(default_factory=list)

    @property
    def errors(self) -> list[str]:
        return [f"{o.label}: {o.error}" for o in self.outcomes if o.status == "error"]


class WebSearchService:
    """Query several free backends and merge/deduplicate the results."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: HttpClient | None = None,
        providers: list[SearchProvider] | None = None,
    ) -> None:
        self.settings = settings
        self.client = client or HttpClient(settings)
        self._owns_client = client is None
        self.providers = providers or build_default_providers(settings, self.client)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def provider_status(self) -> list[dict[str, object]]:
        return [provider.as_dict() for provider in self.providers]

    def search(
        self,
        query: SearchQuery,
        *,
        provider_ids: list[str] | None = None,
    ) -> SearchResponse:
        response = SearchResponse(query=query)
        selected = [
            provider
            for provider in self.providers
            if provider_ids is None or provider.id in provider_ids
        ]
        seen_urls: set[str] = set()
        seen_titles: set[str] = set()

        for provider in selected:
            started = time.monotonic()
            if not provider.operational:
                response.outcomes.append(
                    ProviderOutcome(
                        provider=provider.id,
                        label=provider.label,
                        status="skipped",
                        requires_auth=provider.requires_auth,
                        operational=False,
                    )
                )
                continue
            try:
                results = provider.search(query)
                latency = int((time.monotonic() - started) * 1000)
                added = 0
                for result in results:
                    url_key = canonical_url(result.url) or result.url
                    title_key = result.title.strip().lower()
                    if url_key in seen_urls or (title_key and title_key in seen_titles):
                        continue
                    seen_urls.add(url_key)
                    seen_titles.add(title_key)
                    response.results.append(result)
                    added += 1
                response.outcomes.append(
                    ProviderOutcome(
                        provider=provider.id,
                        label=provider.label,
                        status="ok" if results else "no_results",
                        results=added,
                        latency_ms=latency,
                        requires_auth=provider.requires_auth,
                    )
                )
            except Exception as exc:
                latency = int((time.monotonic() - started) * 1000)
                get_logger(__name__).warning(
                    "search_provider_failed", provider=provider.id, error=str(exc)
                )
                response.outcomes.append(
                    ProviderOutcome(
                        provider=provider.id,
                        label=provider.label,
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                        latency_ms=latency,
                        requires_auth=provider.requires_auth,
                    )
                )
        return response

    def search_topic(
        self,
        topic_label: str,
        *,
        country: str | None = None,
        days: int = 7,
        limit: int | None = None,
        provider_ids: list[str] | None = None,
    ) -> SearchResponse:
        from datetime import timedelta

        from osint_monitor.utils import utcnow

        end = utcnow()
        start = end - timedelta(days=days)
        query = SearchQuery(
            query=topic_label,
            country=country,
            start_date=start.date().isoformat(),
            end_date=end.date().isoformat(),
            limit=limit or self.settings.search_max_results,
        )
        return self.search(query, provider_ids=provider_ids)
