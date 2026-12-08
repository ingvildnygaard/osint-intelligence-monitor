"""Intelligence Overview dashboard page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from osint_monitor.dashboard.components import cached_stats, get_data
from osint_monitor.dashboard.theme import (
    article_table,
    demo_banner,
    metric_row,
    page_header,
    style_figure,
)


def render() -> None:
    data = get_data()
    stats = cached_stats()
    page_header(
        "Intelligence Overview",
        "Collected public information, clustered developments and AI processing status.",
    )
    demo_banner(data.has_demo_data())

    if stats["total_articles"] == 0:
        st.info(
            "The database is empty. Open **System Health** and run the collection pipeline, "
            "or run `python -m osint_monitor.scheduler.daily_scheduler --run-now`."
        )
        return

    metric_row(
        [
            ("Articles", stats["total_articles"], "All collected public items"),
            ("24h", stats["recent_articles"], "Items published or fetched in 24 hours"),
            ("Events", stats["events"], "Clustered developments"),
            (
                "AI items",
                stats["ai_status"].get("processed", 0),
                "Items with a validated AI summary",
            ),
        ]
    )

    left, right = st.columns([3, 2])
    with left:
        volume = data.daily_volume(days=30)
        if not volume.empty:
            figure = px.area(
                volume,
                x="day",
                y="count",
                title="Collection volume (30 days)",
                markers=True,
            )
            st.plotly_chart(style_figure(figure), use_container_width=True)
        else:
            st.info("No dated articles yet.")
    with right:
        topics = data.topic_distribution(days=30)
        if not topics.empty:
            figure = px.bar(
                topics.head(10),
                x="count",
                y="topic",
                orientation="h",
                title="Topic distribution (30 days)",
            ).update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(style_figure(figure), use_container_width=True)
        else:
            st.info("No classified topics yet.")

    st.markdown("## Leading developments")
    events = data.events(days=7, limit=8)
    if events:
        for event in events:
            st.markdown(
                f'<div class="osint-card"><strong>{event.title}</strong><br>'
                f'<span class="osint-tag">{data.catalog.label(event.category)}</span>'
                f'<span class="osint-tag">{event.country or "country unclear"}</span>'
                f'<span class="osint-tag">{event.article_count} item(s)</span>'
                f'<span class="osint-tag">{event.confidence} confidence</span>'
                f'<br><span class="osint-muted">{event.summary or ""}</span></div>',
                unsafe_allow_html=True,
            )
    else:
        st.info("No clustered developments in the last seven days.")

    st.markdown("## Recent high-relevance items")
    articles = sorted(data.articles(days=7, limit=100), key=lambda item: -item.relevance_score)[:15]
    if articles:
        article_table(data.article_frame(articles), height=380)
    else:
        st.info("No recent items.")

    st.markdown("## Latest pipeline runs")
    runs = data.pipeline_frame(limit=5)
    if not runs.empty:
        st.dataframe(runs, width="stretch", hide_index=True)
    else:
        st.info("No pipeline runs recorded yet.")

    ai = data.ai_status()
    if not ai["available"]:
        st.warning(
            "Local AI is not reachable. Summaries remain pending; the platform does not "
            "generate substitute text. See **System Health** for diagnostics."
        )
