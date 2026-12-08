"""Geopolitical Monitoring dashboard page."""

from __future__ import annotations

from osint_monitor.dashboard.topic_page import render_topic_page


def render() -> None:
    render_topic_page(
        title="Geopolitical Monitoring",
        subtitle="Great-power competition, alliances, diplomacy and strategic developments.",
        topic_ids={"geopolitics", "international_relations", "strategic_studies"},
    )
