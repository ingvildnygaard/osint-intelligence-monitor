"""Trend Analysis dashboard page."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import demo_banner, metric_row, page_header, style_figure


def render() -> None:
    data = get_data()
    page_header(
        "Trend Analysis",
        "Deterministic topic growth, emerging entities and reporting-volume signals.",
    )
    demo_banner(data.has_demo_data())

    days = st.selectbox("Window", [7, 14, 30, 90], index=1, format_func=lambda d: f"Last {d} days")
    report = data.trend(days=days)
    metric_row(
        [
            ("Items in window", report.total_articles, None),
            ("Topics observed", len(report.topic_counts), None),
            ("Emerging entities", len(report.emerging_entities), None),
            ("Method", "Rule-based", "Growth compares with the preceding equal window"),
        ]
    )

    left, right = st.columns(2)
    with left:
        if report.daily_counts:
            frame = pd.DataFrame(report.daily_counts)
            figure = px.bar(frame, x="day", y="count", title="Daily volume")
            st.plotly_chart(style_figure(figure, height=320), use_container_width=True)
        else:
            st.info("No dated items in the window.")
    with right:
        if report.topic_growth:
            frame = (
                pd.DataFrame(
                    [
                        {
                            "topic": data.catalog.label(topic),
                            "recent": report.topic_counts.get(topic, 0),
                            "growth": rate,
                        }
                        for topic, rate in report.topic_growth.items()
                    ]
                )
                .sort_values("growth", ascending=False)
                .head(12)
            )
            figure = px.bar(
                frame,
                x="growth",
                y="topic",
                orientation="h",
                title="Topic growth vs previous window",
            ).update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(style_figure(figure, height=320), use_container_width=True)
        else:
            st.info("No topic growth data.")

    st.markdown("## Signals")
    if report.signals:
        for signal in report.signals:
            st.markdown(f"- {signal}")
    else:
        st.info("No signal crossed the reporting threshold.")

    st.markdown("## Emerging entities")
    if report.emerging_entities:
        st.dataframe(
            pd.DataFrame(report.emerging_entities),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info(
            "No entity increased relative to the baseline window. This reflects the collected "
            "corpus, not the absence of real-world activity."
        )

    st.markdown("## AI narrative (optional)")
    st.caption(
        "The metrics above are deterministic. An optional local-model narrative can summarise "
        "them; it is labelled and never replaces the underlying metrics."
    )
    if st.button("Generate AI narrative with the configured local model"):
        with st.spinner("Running local inference…"):
            ai_report = data.trend(days=days, with_ai=True)
        if ai_report.ai_narrative:
            st.markdown(f"**AI narrative:** {ai_report.ai_narrative.get('summary', '')}")
            for signal in ai_report.ai_narrative.get("signals", []):
                st.markdown(
                    f"- {signal.get('signal', '')} "
                    f"({signal.get('direction', 'stable')}, {signal.get('confidence', 'low')})"
                )
            for caveat in ai_report.ai_narrative.get("caveats", []):
                st.caption(f"Caveat: {caveat}")
        else:
            st.warning(
                "AI narrative unavailable. No substitute narrative was generated. "
                f"Detail: {ai_report.ai_error}"
            )
