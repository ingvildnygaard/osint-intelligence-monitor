"""Economic Intelligence dashboard page."""

from __future__ import annotations

from osint_monitor.dashboard.topic_page import render_topic_page


def render() -> None:
    render_topic_page(
        title="Economic Intelligence",
        subtitle="Growth, trade, energy, supply chains and political economy.",
        topic_ids={"economic", "political_economy", "trade_supply_chain", "energy_security"},
    )
