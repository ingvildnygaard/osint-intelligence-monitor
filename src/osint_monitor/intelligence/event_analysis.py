"""Structured event analysis producing the full intelligence block."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from osint_monitor.database.models import Article, EventRecord
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import ANALYST_SYSTEM_PROMPT, source_block
from osint_monitor.intelligence.schemas import EventOutput


@dataclass
class EventAnalysisResult:
    status: str  # processed | failed | skipped
    payload: dict[str, Any] = field(default_factory=dict)
    model: str | None = None
    error: str | None = None


class EventAnalyst:
    """Generate the WHAT/WHO/WHERE/WHY intelligence block for one event."""

    def __init__(self, provider: AIProvider | None) -> None:
        self.provider = provider

    def analyse(
        self,
        event: EventRecord,
        articles: list[Article],
        *,
        max_sources: int = 5,
        max_chars: int = 2600,
    ) -> EventAnalysisResult:
        if self.provider is None:
            return EventAnalysisResult(status="skipped", error="AI disabled or unavailable")
        if not articles:
            return EventAnalysisResult(
                status="skipped", error="no supporting articles for this event"
            )
        blocks = [
            source_block(
                article.title,
                article.source_name,
                article.published_at,
                article.content or article.summary or article.title,
                index=index,
                max_chars=max_chars,
            )
            for index, article in enumerate(articles[:max_sources], start=1)
        ]
        prompt = (
            "Analyse the following development for an intelligence brief.\n"
            f"Working title: {event.title}\n"
            f"Detected category: {event.category}; country: {event.country or 'unclear'}\n\n"
            "Fill every field using ONLY the sources below. Put uncertain or unconfirmed "
            "statements in reported_claims, not in verified_facts. Distinguish your own "
            "analytical_judgments explicitly. List alternative_explanations that fit the "
            "evidence. State missing information in information_gaps. In summary, write a "
            "neutral 2-4 sentence overview. If the sources disagree, say so.\n\n"
            + "\n\n".join(blocks)
        )
        try:
            output: EventOutput = self.provider.generate_structured(
                prompt, EventOutput, system=ANALYST_SYSTEM_PROMPT
            )
        except Exception as exc:
            return EventAnalysisResult(status="failed", model=self.provider.model, error=str(exc))
        payload = output.model_dump()
        # Some small models leave the overview empty even when the structured
        # fields are populated. Reuse the model's own ``what_happened`` text so
        # the report still has an AI overview, without inventing new content.
        if not str(payload.get("summary", "")).strip():
            payload["summary"] = str(payload.get("what_happened", "")).strip()
        return EventAnalysisResult(status="processed", payload=payload, model=self.provider.model)
