"""Shared renderer for topic-focused intelligence pages."""

from __future__ import annotations

from collections import Counter

import pandas as pd
import plotly.express as px
import streamlit as st

from osint_monitor.dashboard.components import (
    article_list,
    event_timeline,
    fetch_articles,
    filters,
    get_data,
)
from osint_monitor.dashboard.theme import demo_banner, metric_row, page_header, style_figure
from osint_monitor.utils import parse_datetime


def render_topic_page(
    *,
    title: str,
    subtitle: str,
    topic_ids: set[str],
    event_limit: int = 8,
) -> None:
    data = get_data()
    page_header(title, subtitle)
    demo_banner(data.has_demo_data())
    filters_dict = filters(data, key=title.lower().replace(" ", "_"), default_days=7)
    selected_topic = filters_dict.get("topic")
    articles = fetch_articles(data, filters_dict)
    if selected_topic:
        articles = [article for article in articles if selected_topic in article.topics]
    else:
        articles = [article for article in articles if topic_ids.intersection(article.topics)]
    events = [
        event
        for event in data.events(days=filters_dict["days"], limit=200)
        if event.category in topic_ids
    ]

    metric_row(
        [
            ("Matching items", len(articles), None),
            ("Developments", len(events), None),
            ("Sources", len({article.source_id for article in articles}), None),
            (
                "Countries",
                len({article.country for article in articles if article.country}),
                None,
            ),
        ]
    )

    left, right = st.columns(2)
    with left:
        moments = [
            parse_datetime(article.published_at or article.fetched_at) for article in articles
        ]
        dates = [moment.date().isoformat() for moment in moments if moment]
        if dates:
            counts = Counter(dates)
            frame = pd.DataFrame([{"day": day, "count": counts[day]} for day in sorted(counts)])
            figure = px.line(frame, x="day", y="count", markers=True, title="Daily volume")
            st.plotly_chart(style_figure(figure, height=300), use_container_width=True)
        else:
            st.info("No dated items for this topic.")
    with right:
        countries = Counter(article.country for article in articles if article.country)
        if countries:
            frame = (
                pd.DataFrame(
                    [{"country": country, "count": count} for country, count in countries.items()]
                )
                .sort_values("count", ascending=False)
                .head(10)
            )
            figure = px.bar(
                frame,
                x="count",
                y="country",
                orientation="h",
                title="Geographic distribution",
            ).update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(style_figure(figure, height=300), use_container_width=True)
        else:
            st.info("No geographic metadata for this topic.")

    st.markdown("## Developments")
    if events:
        for event in events[:event_limit]:
            st.markdown(
                f'<div class="osint-card"><strong>{event.title}</strong><br>'
                f'<span class="osint-tag">{data.catalog.label(event.category)}</span>'
                f'<span class="osint-tag">{event.country or "country unclear"}</span>'
                f'<span class="osint-tag">{event.article_count} item(s)</span>'
                f'<span class="osint-tag">{event.confidence} confidence</span></div>',
                unsafe_allow_html=True,
            )
            bundle = data.event_bundle(event.id)
            if bundle:
                with st.expander("Show supporting timeline"):
                    event_timeline(bundle["articles"])
    else:
        st.info("No clustered developments matched this topic in the selected period.")

    st.markdown("## Items")
    article_list(data, articles, key=title.lower().replace(" ", "_"))
