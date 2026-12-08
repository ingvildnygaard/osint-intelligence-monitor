"""System Health dashboard page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from osint_monitor.collectors.health import SourceHealthChecker
from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import info_banner, metric_row, page_header
from osint_monitor.intelligence.pipeline import IntelligencePipeline
from osint_monitor.research.web_search import WebSearchService


def render() -> None:
    data = get_data()
    page_header(
        "System Health",
        "Source reachability, local AI status, search backends and pipeline history.",
    )

    ai = data.ai_status()
    metric_row(
        [
            ("AI enabled", "yes" if ai["enabled"] else "no", None),
            ("AI reachable", "yes" if ai["available"] else "no", None),
            ("Provider", ai["provider"] or "—", None),
            ("Model", ai["model"] or "—", None),
            ("Installed models", len(ai["models"]), None),
        ]
    )
    if not ai["available"]:
        info_banner(
            "Local AI inference is not reachable. Summaries and analytical judgments remain "
            "pending or unavailable; the platform never substitutes fabricated text. "
            "Check that Ollama is running and the configured model is installed."
        )
    else:
        info_banner(
            f"Local inference available via <strong>{ai['provider']}</strong> using "
            f"<code>{ai['model']}</code>. No cloud API key is required.",
            ok=True,
        )

    st.markdown("## Actions")
    left, middle, right = st.columns(3)
    if left.button("Run source health checks", type="primary"):
        with st.spinner("Probing configured sources…"):
            checker = SourceHealthChecker(data.settings)
            try:
                results = checker.check_all(data.source_catalog.enabled_sources, data.repository)
            finally:
                checker.close()
        healthy = sum(1 for result in results if result.status == "ok")
        info_banner(f"Checked {len(results)} source(s); {healthy} healthy.", ok=True)
        st.rerun()
    if middle.button("Test search backends"):
        with st.spinner("Querying search providers…"):
            service = WebSearchService(data.settings)
            try:
                from osint_monitor.research.search_provider import SearchQuery

                response = service.search(SearchQuery(query="geopolitics", limit=3))
            finally:
                service.close()
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "provider": outcome.label,
                        "status": outcome.status,
                        "results": outcome.results,
                        "error": outcome.error or "",
                    }
                    for outcome in response.outcomes
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    if right.button("Run full collection pipeline"):
        with st.spinner("Collecting, clustering and analysing. This can take several minutes…"):
            pipeline = IntelligencePipeline(data.settings)
            try:
                stats = pipeline.run(use_ai=True)
                info_banner(
                    f"Pipeline finished: {stats.articles_new} new item(s), "
                    f"{stats.events_detected} development(s), "
                    f"{stats.ai_processed} AI summary item(s), "
                    f"{len(stats.errors)} error(s).",
                    ok=not stats.errors,
                )
            except Exception as exc:
                info_banner(f"Pipeline failed: {type(exc).__name__}: {exc}")
        st.rerun()

    st.markdown("## Source status")
    sources = data.source_frame()
    if not sources.empty:
        status_counts = sources["status"].value_counts().to_dict()
        st.caption(f"Status counts: {status_counts}")
        enabled = sources[sources["enabled"]]
        st.dataframe(
            enabled[
                [
                    "name",
                    "category",
                    "type",
                    "country",
                    "reliability",
                    "status",
                    "last_checked",
                    "failures",
                ]
            ],
            width="stretch",
            hide_index=True,
            height=420,
        )
    else:
        st.info("No sources are registered yet.")

    st.markdown("## Recent health checks")
    health = data.health_frame(limit=200)
    if not health.empty:
        st.dataframe(health, width="stretch", hide_index=True, height=300)
    else:
        st.info("No health checks recorded yet. Use the action button above.")

    st.markdown("## Pipeline runs")
    runs = data.pipeline_frame(limit=20)
    if not runs.empty:
        st.dataframe(runs, width="stretch", hide_index=True)
    else:
        st.info("No pipeline runs recorded yet.")

    st.markdown("## Configuration")
    st.json(
        {
            "database": str(data.settings.database_path),
            "reports_dir": str(data.settings.reports_dir),
            "ollama_base_url": data.settings.ollama_base_url,
            "ollama_model": data.settings.ollama_model,
            "ai_enabled": data.settings.ai_enabled,
            "search_max_results": data.settings.search_max_results,
            "request_timeout_seconds": data.settings.http_timeout_seconds,
        }
    )
