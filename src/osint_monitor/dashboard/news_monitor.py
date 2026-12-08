"""News Monitoring dashboard page."""

from __future__ import annotations

import streamlit as st

from osint_monitor.dashboard.components import article_list, fetch_articles, filters, get_data
from osint_monitor.dashboard.theme import metric_row, page_header


def render() -> None:
    data = get_data()
    page_header(
        "News Monitoring",
        "International, regional and specialist reporting collected from configured feeds.",
    )
    filters_dict = filters(data, key="news", default_days=7, category="news")
    articles = fetch_articles(data, filters_dict)
    metric_row(
        [
            ("Items", len(articles), None),
            ("Sources", len({article.source_id for article in articles}), None),
            ("Countries", len({article.country for article in articles if article.country}), None),
            (
                "With AI summary",
                sum(1 for article in articles if article.ai_status == "processed"),
                None,
            ),
        ]
    )
    st.caption(
        "Only headlines, metadata and permitted extracted text are stored. "
        "Every row links to the original publication."
    )
    article_list(data, articles, key="news")
