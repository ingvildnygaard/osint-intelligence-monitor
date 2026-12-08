"""Potential-implications assessment (AI first, transparent fallback)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from osint_monitor.database.models import Article, EventRecord
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import ANALYST_SYSTEM_PROMPT, source_block
from osint_monitor.intelligence.schemas import ImplicationOutput

WATCH_BY_TOPIC: dict[str, list[str]] = {
    "geopolitics": [
        "Alliance statements and force posture",
        "Diplomatic messaging and reciprocal measures",
    ],
    "international_relations": [
        "Official communiques and negotiating positions",
        "Changes in multilateral voting or alignment",
    ],
    "political_development": [
        "Legislative outcomes and coalition stability",
        "Electoral or protest dynamics",
    ],
    "political_economy": [
        "Policy rates, fiscal announcements and market reaction",
        "Regulatory decisions affecting affected sectors",
    ],
    "economic": [
        "Growth, inflation and trade data releases",
        "Supply-chain and investment announcements",
    ],
    "defence_security": [
        "Procurement decisions and force deployments",
        "Alliance commitments and military exercises",
    ],
    "conflict_instability": [
        "Front-line changes and casualty reporting",
        "Humanitarian access and displacement figures",
    ],
    "energy_security": [
        "Supply volumes, infrastructure status and price signals",
        "Export/import policy changes",
    ],
    "trade_supply_chain": [
        "Tariff, export-control and customs decisions",
        "Shipping and logistics disruption indicators",
    ],
    "cybersecurity": [
        "Vulnerability disclosures and patch adoption",
        "Attribution statements and incident scope",
    ],
    "strategic_studies": [
        "Doctrine and capability developments",
        "Long-range force-planning signals",
    ],
    "institutional": [
        "Institutional decisions and implementation timelines",
        "Member-state compliance and follow-up",
    ],
    "unclassified": ["Additional independent sourcing on the development"],
}


@dataclass
class ImplicationAssessment:
    output: ImplicationOutput
    method: str  # ai | rule_based
    status: str = "processed"
    error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class ImplicationEngine:
    """Assess what a development could imply, without inventing evidence."""

    def __init__(self, provider: AIProvider | None = None) -> None:
        self.provider = provider

    def assess(
        self, event: EventRecord, articles: list[Article], *, max_sources: int = 4
    ) -> ImplicationAssessment:
        baseline = self._rule_based(event, articles)
        if self.provider is None:
            return baseline
        blocks = [
            source_block(
                article.title,
                article.source_name,
                article.published_at,
                article.content or article.summary or article.title,
                index=index,
                max_chars=2200,
            )
            for index, article in enumerate(articles[:max_sources], start=1)
        ]
        prompt = (
            f"Development: {event.title}\n"
            f"Category: {event.category}; country: {event.country or 'unclear'}\n\n"
            "Based only on the sources below, list potential implications, risks, "
            "opportunities and concrete things to monitor next. Do not invent facts; "
            "if evidence is thin, return few items and say so via confidence.\n\n"
            + "\n\n".join(blocks)
        )
        try:
            output = self.provider.generate_structured(
                prompt, ImplicationOutput, system=ANALYST_SYSTEM_PROMPT
            )
        except Exception as exc:
            baseline.status = "failed"
            baseline.error = str(exc)
            return baseline
        return ImplicationAssessment(output=output, method="ai")

    def _rule_based(self, event: EventRecord, articles: list[Article]) -> ImplicationAssessment:
        source_count = len({article.source_id for article in articles})
        watch = WATCH_BY_TOPIC.get(event.category, WATCH_BY_TOPIC["unclassified"])
        implications = [
            f"The available reporting characterises this as a {event.category} development; "
            "second-order effects cannot be established from the collected sources alone."
        ]
        official = [
            article.source_name
            for article in articles
            if article.category in {"government", "institutional"}
        ]
        if official:
            official_sources = ", ".join(sorted(set(official))[:3])
            implications.append(
                "Official reporting is present ("
                + official_sources
                + "); statements should be read as institutional positions, "
                "not independent confirmation."
            )
        implications.append(
            f"Evidence base: {len(articles)} item(s) from {source_count} distinct source(s)."
        )
        output = ImplicationOutput(
            implications=implications,
            risks=[],
            opportunities=[],
            watch_items=watch,
            confidence=event.confidence,  # type: ignore[arg-type]
        )
        return ImplicationAssessment(
            output=output,
            method="rule_based",
            extra={"note": "Deterministic assessment; no AI inference used."},
        )
