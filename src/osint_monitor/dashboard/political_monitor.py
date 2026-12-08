"""Political Intelligence dashboard page."""

from __future__ import annotations

from osint_monitor.dashboard.topic_page import render_topic_page


def render() -> None:
    render_topic_page(
        title="Political Intelligence",
        subtitle="Elections, governance, political economy and international relations.",
        topic_ids={"political_development", "political_economy", "international_relations"},
    )
