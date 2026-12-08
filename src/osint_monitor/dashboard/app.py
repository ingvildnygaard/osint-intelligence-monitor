"""Streamlit dashboard entry point.

Run with::

    streamlit run src/osint_monitor/dashboard/app.py
    # or
    python -m osint_monitor.dashboard.app
"""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from osint_monitor.dashboard import (
    academic_monitor,
    daily_reports,
    data_explorer,
    economic_monitor,
    event_analysis,
    geopolitical_monitor,
    news_monitor,
    overview,
    political_monitor,
    search_research,
    security_monitor,
    system_health,
    trend_analysis,
)
from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import apply_theme

PAGES: dict[str, Callable[[], None]] = {
    "Overview": overview.render,
    "News Monitoring": news_monitor.render,
    "Academic Research": academic_monitor.render,
    "Political Intelligence": political_monitor.render,
    "Economic Intelligence": economic_monitor.render,
    "Security Monitoring": security_monitor.render,
    "Geopolitical Monitoring": geopolitical_monitor.render,
    "Event Analysis": event_analysis.render,
    "Trend Analysis": trend_analysis.render,
    "Daily Reports": daily_reports.render,
    "Intelligence Search": search_research.render,
    "Data Explorer": data_explorer.render,
    "System Health": system_health.render,
}


def _sidebar_navigation() -> str:
    with st.sidebar:
        st.markdown(
            '<div class="osint-brand">OSINT Platform</div>'
            '<div style="font-size:20px;font-weight:700;color:#f2f7ff;margin-bottom:14px;">'
            "Intelligence Monitor</div>",
            unsafe_allow_html=True,
        )
        page = st.radio(
            "Navigation",
            options=list(PAGES),
            label_visibility="collapsed",
            key="nav_page",
        )
        st.markdown("---")
        try:
            data = get_data()
            stats = data.stats()
            ai = data.ai_status()
            st.caption(f"**{stats['total_articles']}** items · **{stats['events']}** events")
            if ai["available"]:
                st.markdown(
                    f"<span style='color:#3ddc97;font-size:12px;'>● AI online</span> "
                    f"<span style='color:#8fa3bd;font-size:12px;'>{ai['model']}</span>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    "<span style='color:#ff6b6b;font-size:12px;'>● AI unavailable</span>",
                    unsafe_allow_html=True,
                )
        except Exception as exc:
            st.caption(f"Status unavailable: {type(exc).__name__}")
        st.markdown("---")
        st.caption(
            "Local-first OSINT platform. Public sources only; analytical judgments are labelled."
        )
    return page


def main() -> None:
    st.set_page_config(
        page_title="OSINT Intelligence Platform",
        page_icon="🛰️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_theme()
    page = _sidebar_navigation()
    PAGES[page]()


if __name__ == "__main__":  # pragma: no cover
    main()
