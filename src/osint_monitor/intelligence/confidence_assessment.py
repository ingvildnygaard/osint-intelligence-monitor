"""Confidence assessment grounded in observable evidence signals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from osint_monitor.database.models import Article, EventRecord
from osint_monitor.intelligence.schemas import ConfidenceLevel, ConfidenceOutput
from osint_monitor.utils import parse_datetime, utcnow

OFFICIAL_CATEGORIES = {"government", "institutional"}


@dataclass
class ConfidenceAssessment:
    output: ConfidenceOutput
    method: str = "rule_based"


class ConfidenceAssessor:
    """Score confidence from source count, diversity, official share and recency.

    This scores the strength of the *reporting base*, not the truth of the claims.
    """

    def assess(self, event: EventRecord, articles: list[Article]) -> ConfidenceAssessment:
        if not articles:
            return ConfidenceAssessment(
                output=ConfidenceOutput(
                    level="low",
                    score=0.0,
                    rationale="No supporting articles were supplied.",
                    evidence_strength="none",
                    information_gaps=["No verifiable sources attached to this event."],
                )
            )

        source_ids = {article.source_id for article in articles}
        official = sum(1 for article in articles if article.category in OFFICIAL_CATEGORIES)
        average_relevance = sum(article.relevance_score for article in articles) / len(articles)
        recent_cutoff = utcnow() - timedelta(days=7)
        recent = sum(
            1
            for article in articles
            if (parse_datetime(article.published_at or article.fetched_at) or recent_cutoff)
            >= recent_cutoff
        )

        score = (
            0.30 * min(1.0, len(source_ids) / 4.0)
            + 0.20 * min(1.0, len(articles) / 6.0)
            + 0.20 * min(1.0, official / max(len(articles), 1))
            + 0.20 * average_relevance
            + 0.10 * min(1.0, recent / len(articles))
        )
        score = round(min(1.0, score), 2)
        level: ConfidenceLevel = "high" if score >= 0.7 else "medium" if score >= 0.4 else "low"
        gaps: list[str] = []
        if len(source_ids) < 2:
            gaps.append("Only one distinct source; independent corroboration is missing.")
        if official == 0:
            gaps.append("No official/institutional source in the evidence base.")
        if average_relevance < 0.4:
            gaps.append("Average topical relevance is low.")
        if recent < len(articles):
            gaps.append("Some reporting is older than seven days.")

        rationale = (
            f"{len(articles)} article(s) from {len(source_ids)} source(s); "
            f"official share {official}/{len(articles)}; average relevance "
            f"{average_relevance:.2f}; score {score:.2f}. "
            "This measures reporting strength, not factual certainty."
        )
        return ConfidenceAssessment(
            output=ConfidenceOutput(
                level=level,
                score=score,
                rationale=rationale,
                evidence_strength=f"{len(source_ids)} independent source(s)",
                information_gaps=gaps,
            )
        )
