"""Article and event summarisation via the configured AI provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from osint_monitor.database.models import Article, EventRecord
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import SYSTEM_PROMPT, source_block
from osint_monitor.intelligence.schemas import SummaryOutput


@dataclass
class AnalysisResult:
    """Outcome of one AI analysis call (never a fabricated fallback)."""

    status: str  # processed | failed | skipped
    method: str
    payload: dict[str, Any] = field(default_factory=dict)
    model: str | None = None
    error: str | None = None
    latency_ms: int = 0


class Summarizer:
    """Produce neutral summaries grounded in the source text."""

    def __init__(self, provider: AIProvider | None) -> None:
        self.provider = provider

    def summarize_article(self, article: Article, *, max_chars: int = 3500) -> AnalysisResult:
        if self.provider is None:
            return AnalysisResult(
                status="skipped", method="none", error="AI disabled or unavailable"
            )
        text = article.content or article.summary or ""
        if not text.strip():
            return AnalysisResult(
                status="skipped", method="ai", error="no text available to summarise"
            )
        prompt = (
            "Summarise the following public source for an intelligence analyst.\n"
            "Focus on actors, decisions, dates, numbers and stated consequences. "
            "Do not add background that is not in the text.\n\n"
            + source_block(
                article.title,
                article.source_name,
                article.published_at,
                text,
                max_chars=max_chars,
            )
        )
        try:
            response = self.provider.generate_structured(
                prompt, SummaryOutput, system=SYSTEM_PROMPT
            )
        except Exception as exc:
            return AnalysisResult(
                status="failed", method="ai", model=self.provider.model, error=str(exc)
            )
        return AnalysisResult(
            status="processed",
            method="ai",
            model=self.provider.model,
            payload=response.model_dump(),
        )

    def summarize_event(
        self,
        event: EventRecord,
        articles: list[Article],
        *,
        max_sources: int = 4,
        max_chars: int = 2200,
    ) -> AnalysisResult:
        if self.provider is None:
            return AnalysisResult(
                status="skipped", method="none", error="AI disabled or unavailable"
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
            f"Several sources appear to describe the same development: {event.title}\n"
            "Write a neutral summary using only these sources. Note where they differ.\n\n"
            + "\n\n".join(blocks)
        )
        try:
            response = self.provider.generate_structured(
                prompt, SummaryOutput, system=SYSTEM_PROMPT
            )
        except Exception as exc:
            return AnalysisResult(
                status="failed", method="ai", model=self.provider.model, error=str(exc)
            )
        return AnalysisResult(
            status="processed",
            method="ai",
            model=self.provider.model,
            payload=response.model_dump(),
        )
