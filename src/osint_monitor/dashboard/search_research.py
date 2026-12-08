"""Intelligence Search dashboard page: local corpus plus free web backends."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import info_banner, metric_row, page_header
from osint_monitor.research.research_orchestrator import ResearchOrchestrator
from osint_monitor.research.search_provider import SearchQuery
from osint_monitor.research.web_search import WebSearchService


def render() -> None:
    data = get_data()
    page_header(
        "Intelligence Search",
        "Search the local archive and query pluggable free backends: GDELT, OpenAlex, "
        "Crossref, arXiv, Wikipedia and DuckDuckGo.",
    )

    st.markdown("## Local archive search")
    local_query = st.text_input(
        "Search collected titles, summaries and extracted text", key="local_query"
    )
    if local_query:
        results = data.repository.search_local(local_query, limit=100)
        metric_row(
            [
                ("Matches", len(results), None),
                ("Sources", len({article.source_id for article in results}), None),
                (
                    "Countries",
                    len({article.country for article in results if article.country}),
                    None,
                ),
            ]
        )
        if results:
            st.dataframe(
                data.article_frame(results),
                width="stretch",
                hide_index=True,
                height=420,
                column_config={
                    "url": st.column_config.LinkColumn("Source", display_text="open"),
                    "relevance": st.column_config.ProgressColumn(
                        "Relevance", min_value=0.0, max_value=1.0, format="%.2f"
                    ),
                },
            )
        else:
            st.info("No local items matched. Try the live search below.")

    st.markdown("---")
    st.markdown("## Live multi-provider search")
    st.caption(
        "Backends are free and require no API key for the default set. Each provider reports "
        "its own status; one failing backend never stops the others."
    )

    with st.form("live_search"):
        query_text = st.text_input("Query", value="energy security")
        providers = st.multiselect(
            "Providers",
            options=["gdelt", "openalex", "crossref", "arxiv", "wikipedia", "duckduckgo"],
            default=["gdelt", "openalex", "wikipedia"],
        )
        columns = st.columns(3)
        limit = columns[0].slider("Results per provider", 3, 25, 8)
        country = columns[1].text_input("Country filter (optional)")
        days = columns[2].number_input("Lookback days", min_value=1, max_value=365, value=30)
        store = st.checkbox("Store results in the local database", value=False)
        extract = st.checkbox("Extract article text where permitted (robots-aware)", value=False)
        submitted = st.form_submit_button("Search", type="primary")

    if submitted:
        from datetime import timedelta

        from osint_monitor.utils import utcnow

        query = SearchQuery(
            query=query_text,
            limit=limit,
            country=country or None,
            start_date=(utcnow() - timedelta(days=days)).date().isoformat(),
            end_date=utcnow().date().isoformat(),
        )
        with st.spinner("Querying providers…"):
            if store:
                orchestrator = ResearchOrchestrator(data.settings, data.catalog, data.repository)
                try:
                    outcome = orchestrator.search_and_store(
                        query,
                        provider_ids=providers,
                        extract_top=limit if extract else 0,
                    )
                finally:
                    orchestrator.close()
                provider_outcomes = outcome.outcomes
                rows = [
                    {
                        "title": article.title,
                        "source": article.source_name,
                        "category": article.category,
                        "published": article.published_at or "",
                        "url": article.url,
                    }
                    for article in outcome.articles
                ]
                stored = outcome.inserted
                extracted = outcome.extracted
            else:
                service = WebSearchService(data.settings)
                try:
                    response = service.search(query, provider_ids=providers)
                finally:
                    service.close()
                provider_outcomes = response.outcomes
                rows = [
                    {
                        "title": result.title,
                        "source": result.source_name or result.provider,
                        "category": result.category,
                        "published": result.published_at or "",
                        "url": result.url,
                    }
                    for result in response.results
                ]
                stored = 0
                extracted = 0
        st.session_state["live_search_rows"] = rows
        st.session_state["live_search_outcomes"] = provider_outcomes
        st.session_state["live_search_stored"] = stored
        st.session_state["live_search_extracted"] = extracted
        st.session_state["live_search_store"] = store

    outcomes = st.session_state.get("live_search_outcomes")
    if outcomes is not None:
        st.markdown("### Provider status")
        status_frame = pd.DataFrame(
            [
                {
                    "provider": outcome.label,
                    "status": outcome.status,
                    "results": outcome.results,
                    "auth required": outcome.requires_auth,
                    "error": outcome.error or "",
                }
                for outcome in outcomes
            ]
        )
        st.dataframe(status_frame, width="stretch", hide_index=True)

        rows = st.session_state.get("live_search_rows", [])
        if rows:
            st.markdown("### Results")
            st.dataframe(
                pd.DataFrame(rows),
                width="stretch",
                hide_index=True,
                column_config={"url": st.column_config.LinkColumn("Link", display_text="open")},
            )
            store = st.session_state.get("live_search_store", False)
            if store:
                info_banner(
                    f"Stored {st.session_state.get('live_search_stored', 0)} new item(s); "
                    f"extracted text for "
                    f"{st.session_state.get('live_search_extracted', 0)} item(s).",
                    ok=True,
                )
            else:
                info_banner("Results displayed only; storage was disabled.")
        elif outcomes:
            info_banner(
                "No results returned. Providers may be rate-limited or the query returned "
                "nothing; inspect the status table above."
            )
