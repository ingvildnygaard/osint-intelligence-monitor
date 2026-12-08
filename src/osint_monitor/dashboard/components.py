"""Reusable dashboard components."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from osint_monitor.dashboard.data import DashboardData
from osint_monitor.dashboard.theme import (
    article_table,
    confidence_badge,
    style_figure,
)
from osint_monitor.database.models import Article
from osint_monitor.utils import parse_datetime


@st.cache_resource(show_spinner=False)
def get_data() -> DashboardData:
    return DashboardData()


@st.cache_data(ttl=60, show_spinner=False)
def cached_stats() -> dict[str, Any]:
    return get_data().stats()


def filters(
    data: DashboardData,
    *,
    key: str,
    default_days: int = 7,
    category: str | None = None,
    show_search: bool = True,
) -> dict[str, Any]:
    """Render standard period/topic/country/source filters in the sidebar."""
    with st.sidebar:
        st.markdown("### Filters")
        days = st.selectbox(
            "Period",
            options=[1, 3, 7, 14, 30, 90],
            index=[1, 3, 7, 14, 30, 90].index(default_days),
            format_func=lambda value: f"Last {value} day(s)",
            key=f"{key}_days",
        )
        topic_labels = {"": "All topics", **data.topic_options()}
        topic = st.selectbox(
            "Topic",
            options=list(topic_labels),
            format_func=lambda value: topic_labels[value],
            key=f"{key}_topic",
        )
        articles = data.articles(days=days, category=category, limit=2000)
        countries = sorted({article.country for article in articles if article.country})
        country = st.selectbox(
            "Country",
            options=["", *countries],
            format_func=lambda value: value or "All countries",
            key=f"{key}_country",
        )
        sources = sorted({article.source_name for article in articles})
        source = st.selectbox(
            "Source",
            options=["", *sources],
            format_func=lambda value: value or "All sources",
            key=f"{key}_source",
        )
        search = st.text_input("Search title/summary", key=f"{key}_search") if show_search else ""
    return {
        "days": days,
        "topic": topic or None,
        "country": country or None,
        "source": source or None,
        "search": search or None,
        "category": category,
    }


def fetch_articles(data: DashboardData, filters_dict: dict[str, Any]) -> list[Article]:
    source_name = filters_dict.get("source")
    source_id = None
    if source_name:
        source_id = next(
            (source.id for source in data.source_catalog.sources if source.name == source_name),
            None,
        )
    return data.articles(
        category=filters_dict.get("category"),
        topic=filters_dict.get("topic"),
        country=filters_dict.get("country"),
        source_id=source_id,
        days=filters_dict.get("days"),
        search=filters_dict.get("search"),
        limit=1000,
    )


def article_list(data: DashboardData, articles: list[Article], *, key: str) -> None:
    if not articles:
        st.info("No collected items match the current filters.")
        return
    article_table(data.article_frame(articles))
    options = {f"{article.title[:110]} — {article.source_name}": article.id for article in articles}
    selected = st.selectbox("Inspect an item", options=list(options), key=f"{key}_select")
    if selected:
        detail = data.article_detail(options[selected])
        if detail:
            render_article_detail(detail, data)


def render_article_detail(detail: dict[str, Any], data: DashboardData) -> None:
    article: Article = detail["article"]
    st.markdown(f"### [{article.title}]({article.url})")
    chips = [
        f'<span class="osint-tag">{article.source_name}</span>',
        f'<span class="osint-tag">{article.category}</span>',
        f'<span class="osint-tag">{(article.published_at or article.fetched_at)[:16]}</span>',
    ]
    if article.country:
        chips.append(f'<span class="osint-tag">{article.country}</span>')
    for topic in article.topics:
        chips.append(f'<span class="osint-tag">{data.catalog.label(topic)}</span>')
    st.markdown(" ".join(chips), unsafe_allow_html=True)

    summary = detail.get("summary")
    status = detail.get("summary_status")
    if summary:
        st.markdown("#### AI summary")
        st.write(summary.get("summary", ""))
        if summary.get("key_points"):
            for point in summary["key_points"]:
                st.markdown(f"- {point}")
        st.caption(
            f"Structured AI output · confidence {summary.get('confidence', 'unknown')} · "
            f"status {status}"
        )
        if summary.get("caveats"):
            st.caption("Caveats: " + "; ".join(map(str, summary["caveats"])))
    elif status == "failed":
        st.warning(
            "AI summarisation failed for this item. No substitute text was generated; "
            "the original source link and extracted text remain available below."
        )
    else:
        st.caption("No AI summary yet (pending or AI unavailable). No fallback text is fabricated.")

    st.markdown("#### Source text")
    text = article.content or article.summary or "No extracted text stored."
    with st.expander("Show extracted public text", expanded=False):
        st.write(text[:6000])

    entities = detail.get("entities") or []
    if entities:
        st.markdown("#### Entities")
        st.markdown(
            " ".join(
                f'<span class="osint-tag">{name} · {kind}</span>' for name, kind in entities[:20]
            ),
            unsafe_allow_html=True,
        )
    if article.doi:
        st.markdown(f"**DOI:** {article.doi}")
    if article.full_text_url:
        st.markdown(f"[Open-access full text]({article.full_text_url})")


def event_timeline(articles: list[Article], *, title: str = "Reporting timeline") -> None:
    moments = []
    for article in articles:
        moment = parse_datetime(article.published_at or article.fetched_at)
        if moment:
            moments.append({"date": moment.date(), "source": article.source_name})
    if not moments:
        return
    frame = pd.DataFrame(moments)
    counts = frame.groupby("date").size().reset_index(name="items")
    figure = px.bar(counts, x="date", y="items", title=title)
    st.plotly_chart(style_figure(figure, height=260), use_container_width=True)


def render_event_bundle(bundle: dict[str, Any], data: DashboardData) -> None:
    event = bundle["event"]
    analyses = bundle["analyses"]
    articles = bundle["articles"]
    st.markdown(f"### {event.title}")
    st.markdown(
        " ".join(
            [
                f'<span class="osint-tag">{data.catalog.label(event.category)}</span>',
                f'<span class="osint-tag">{event.country or "country unclear"}</span>',
                f'<span class="osint-tag">{event.region or "region unclear"}</span>',
                confidence_badge(event.confidence),
            ]
        ),
        unsafe_allow_html=True,
    )
    metric_row_values = [
        ("Supporting items", event.article_count, None),
        ("Distinct sources", len({article.source_id for article in articles}), None),
        ("Significance", f"{event.significance:.2f}", "Ranking of reporting volume and diversity"),
        ("First seen", (event.first_seen or "")[:16], None),
        ("Last seen", (event.last_seen or "")[:16], None),
    ]
    columns = st.columns(len(metric_row_values))
    for column, (label, value, help_text) in zip(columns, metric_row_values, strict=False):
        column.metric(label, value, help=help_text)

    brief = analyses.get("event_brief")
    if brief:
        st.markdown("#### Structured intelligence assessment")
        order = [
            ("WHAT HAPPENED", "what_happened"),
            ("WHO IS INVOLVED", "who_is_involved"),
            ("WHERE", "where"),
            ("WHEN", "when"),
            ("WHY IT MATTERS", "why_it_matters"),
            ("WHAT HAS CHANGED", "what_changed"),
            ("POTENTIAL IMPLICATIONS", "potential_implications"),
            ("WHAT TO MONITOR NEXT", "what_to_monitor"),
        ]
        for label, field in order:
            if brief.get(field):
                st.markdown(f"**{label}:** {brief[field]}")
        if brief.get("summary"):
            st.markdown(f"**Summary:** {brief['summary']}")
        for label, field in (
            ("Verified facts (as reported)", "verified_facts"),
            ("Reported claims", "reported_claims"),
            ("Analytical judgments", "analytical_judgments"),
            ("Alternative explanations", "alternative_explanations"),
            ("Information gaps", "information_gaps"),
        ):
            values = brief.get(field) or []
            if values:
                st.markdown(f"**{label}:**")
                for value in values:
                    st.markdown(f"- {value}")
    else:
        st.info(
            "No validated AI event brief is stored for this event. The event summary below is "
            "assembled deterministically from collected metadata."
        )
        if event.summary:
            st.write(event.summary)

    implications = analyses.get("implications")
    if implications:
        st.markdown("#### Potential implications")
        for item in implications.get("implications", []):
            st.markdown(f"- [Analytical judgment] {item}")
        for item in implications.get("risks", []):
            st.markdown(f"- [Risk] {item}")
        for item in implications.get("watch_items", []):
            st.markdown(f"- [Monitor] {item}")

    confidence = analyses.get("confidence")
    if confidence:
        st.markdown("#### Confidence assessment")
        st.markdown(
            f"**Level:** {confidence.get('level', 'unknown')} "
            f"(score {confidence.get('score', 'n/a')})  \n"
            f"{confidence.get('rationale', '')}"
        )
        for gap in confidence.get("information_gaps", []):
            st.markdown(f"- {gap}")

    if articles:
        st.markdown("#### Supporting sources")
        article_table(data.article_frame(articles), height=320)
        event_timeline(articles)


def placeholder_page(title: str, description: str) -> None:
    st.markdown(f"## {title}")
    st.info(description)
