"""Academic Research dashboard page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from osint_monitor.dashboard.components import (
    article_list,
    fetch_articles,
    filters,
    get_data,
)
from osint_monitor.dashboard.theme import info_banner, metric_row, page_header
from osint_monitor.research.research_orchestrator import ResearchOrchestrator
from osint_monitor.research.search_provider import SearchQuery


def render() -> None:
    data = get_data()
    page_header(
        "Academic Research",
        "OpenAlex, Crossref and arXiv publications matched to the platform's research topics.",
    )
    filters_dict = filters(data, key="academic", default_days=30, category="academic")
    articles = fetch_articles(data, filters_dict)
    open_access = sum(1 for article in articles if article.open_access)
    metric_row(
        [
            ("Publications", len(articles), None),
            ("Open access", open_access, None),
            ("Journals", len({article.journal for article in articles if article.journal}), None),
            ("With DOI", sum(1 for article in articles if article.doi), None),
        ]
    )

    with st.expander("Live academic search (queries OpenAlex, Crossref and arXiv)", expanded=False):
        query_text = st.text_input(
            "Search terms",
            value="energy security",
            help="Searches the three configured academic providers. Results can be stored.",
        )
        per_provider = st.slider("Results per provider", 3, 20, 5)
        store = st.checkbox("Store results in the local database", value=False)
        if st.button("Run academic search", type="primary"):
            query = SearchQuery(query=query_text, limit=per_provider)
            providers = ["openalex", "crossref", "arxiv"]
            with st.spinner("Querying academic providers…"):
                if store:
                    orchestrator = ResearchOrchestrator(
                        data.settings, data.catalog, data.repository
                    )
                    try:
                        outcome = orchestrator.search_and_store(query, provider_ids=providers)
                    finally:
                        orchestrator.close()
                    outcomes = outcome.outcomes
                    rows = [
                        {
                            "title": article.title,
                            "source": article.source_name,
                            "published": article.published_at,
                            "doi": article.doi or "",
                            "url": article.url,
                        }
                        for article in outcome.articles
                    ]
                    stored = outcome.inserted
                else:
                    from osint_monitor.research.web_search import WebSearchService

                    service = WebSearchService(data.settings)
                    try:
                        response = service.search(query, provider_ids=providers)
                    finally:
                        service.close()
                    outcomes = response.outcomes
                    rows = [
                        {
                            "title": result.title,
                            "source": result.source_name,
                            "published": result.published_at,
                            "doi": result.doi or "",
                            "url": result.url,
                        }
                        for result in response.results
                    ]
                    stored = 0
            for provider in outcomes:
                if provider.status == "ok":
                    st.markdown(f"**{provider.label}:** {provider.results} result(s)")
                else:
                    detail = provider.error or "no results"
                    st.markdown(f"**{provider.label}:** {provider.status} — {detail}")
            if rows:
                st.dataframe(
                    pd.DataFrame(rows),
                    width="stretch",
                    hide_index=True,
                    column_config={"url": st.column_config.LinkColumn("Link", display_text="open")},
                )
                if store:
                    info_banner(f"Stored {stored} new item(s).", ok=True)
                else:
                    info_banner("Results displayed only; storage was disabled.")

    article_list(data, articles, key="academic")
