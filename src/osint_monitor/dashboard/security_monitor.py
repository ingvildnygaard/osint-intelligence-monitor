"""Security Monitoring dashboard page."""

from __future__ import annotations

from osint_monitor.dashboard.topic_page import render_topic_page


def render() -> None:
    render_topic_page(
        title="Security Monitoring",
        subtitle="Defence, cyber operations, conflict and instability reporting.",
        topic_ids={"defence_security", "cybersecurity", "conflict_instability"},
    )
