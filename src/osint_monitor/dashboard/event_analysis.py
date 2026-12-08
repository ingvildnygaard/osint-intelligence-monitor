"""Event Analysis dashboard page."""

from __future__ import annotations

import streamlit as st

from osint_monitor.dashboard.components import get_data, render_event_bundle
from osint_monitor.dashboard.theme import demo_banner, page_header


def render() -> None:
    data = get_data()
    page_header(
        "Event Analysis",
        "Clustered developments, structured assessments and their supporting sources.",
    )
    demo_banner(data.has_demo_data())

    with st.sidebar:
        st.markdown("### Filters")
        days = st.selectbox("Period", [1, 3, 7, 14, 30, 90], index=2, key="events_days")
        events = data.events(days=days, limit=300)
        categories = sorted({event.category for event in events})
        category_labels = {"": "All categories", **{c: data.catalog.label(c) for c in categories}}
        category = st.selectbox(
            "Category",
            options=list(category_labels),
            format_func=lambda value: category_labels[value],
            key="events_category",
        )
        confidence = st.selectbox(
            "Confidence", ["", "high", "medium", "low"], key="events_confidence"
        )
        min_significance = st.slider(
            "Minimum significance", 0.0, 1.0, 0.0, 0.05, key="events_significance"
        )

    filtered = [
        event
        for event in events
        if (not category or event.category == category)
        and (not confidence or event.confidence == confidence)
        and event.significance >= min_significance
    ]
    if not filtered:
        st.info(
            "No clustered developments match the filters. "
            "Run collection first, or widen the period."
        )
        return

    frame = data.event_frame(filtered)
    st.dataframe(
        frame,
        width="stretch",
        height=300,
        hide_index=True,
        column_config={
            "significance": st.column_config.ProgressColumn(
                "Significance", min_value=0.0, max_value=1.0, format="%.2f"
            )
        },
    )
    options = {f"{event.title[:110]} ({event.confidence})": event.id for event in filtered}
    selected = st.selectbox("Open development", options=list(options), key="event_selected")
    if selected:
        bundle = data.event_bundle(options[selected])
        if bundle:
            st.markdown("---")
            render_event_bundle(bundle, data)
