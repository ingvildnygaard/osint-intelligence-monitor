"""Data Explorer dashboard page."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import demo_banner, metric_row, page_header
from osint_monitor.utils import to_iso, utcnow


def render() -> None:
    data = get_data()
    page_header(
        "Data Explorer",
        "Filter, inspect and export the normalised corpus. Every row retains its original URL.",
    )
    demo_banner(data.has_demo_data())

    with st.sidebar:
        st.markdown("### Explorer filters")
        days = st.selectbox("Period", [1, 3, 7, 14, 30, 90, 365], index=4, key="explore_days")
        category = st.selectbox(
            "Category",
            [
                "",
                "news",
                "academic",
                "government",
                "institutional",
                "think_tank",
                "data",
                "web",
                "reference",
            ],
            key="explore_category",
        )
        topic_labels = {"": "All topics", **data.topic_options()}
        topic = st.selectbox(
            "Topic",
            options=list(topic_labels),
            format_func=lambda value: topic_labels[value],
            key="explore_topic",
        )
        search = st.text_input("Text search", key="explore_search")
        limit = st.slider("Maximum rows", 50, 2000, 500, 50, key="explore_limit")

    articles = data.articles(
        category=category or None,
        topic=topic or None,
        days=days,
        search=search or None,
        limit=limit,
    )
    metric_row(
        [
            ("Rows", len(articles), None),
            ("Sources", len({article.source_id for article in articles}), None),
            ("Countries", len({article.country for article in articles if article.country}), None),
            ("Demo rows", sum(1 for article in articles if article.is_demo), None),
        ]
    )

    frame = data.article_frame(articles)
    if frame.empty:
        st.info("No rows match the current filters.")
    else:
        st.dataframe(
            frame,
            width="stretch",
            hide_index=True,
            height=520,
            column_config={
                "url": st.column_config.LinkColumn("Source", display_text="open"),
                "relevance": st.column_config.ProgressColumn(
                    "Relevance", min_value=0.0, max_value=1.0, format="%.2f"
                ),
            },
        )
        st.download_button(
            "Download filtered rows as CSV",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name=f"osint-articles-{utcnow().date().isoformat()}.csv",
            mime="text/csv",
        )

    st.markdown("## Entity index")
    entities = data.repository.entity_counts(days=days, limit=40)
    if entities:
        st.dataframe(pd.DataFrame(entities), width="stretch", hide_index=True, height=320)
    else:
        st.info("No extracted entities in this window.")

    st.markdown("## Data volume")
    stats = data.repository.stats(since=to_iso(utcnow() - timedelta(days=days)))
    st.json(
        {
            "total_articles": stats["total_articles"],
            "by_category": stats["by_category"],
            "by_country": stats["by_country"],
            "by_source": stats["by_source"],
            "ai_status": stats["ai_status"],
        }
    )
