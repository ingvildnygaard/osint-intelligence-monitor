"""Pydantic schemas for validated AI and analytical outputs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConfidenceLevel = Literal["low", "medium", "high"]
EntityType = Literal["person", "organization", "country", "location", "event", "other"]


class StrictModel(BaseModel):
    """Base model that ignores extra keys the local model may add."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class HealthCheckOutput(StrictModel):
    """Minimal validated payload used by the ``ai-check --generate`` command."""

    status: Literal["ok"]
    ready: bool = True
    model_family: str = ""


class SummaryOutput(StrictModel):
    summary: str = Field(description="Neutral 2-4 sentence summary of the source")
    key_points: list[str] = Field(default_factory=list, description="At most 5 key points")
    confidence: ConfidenceLevel = "medium"
    caveats: list[str] = Field(default_factory=list)


class ClassificationOutput(StrictModel):
    primary_topic: str
    secondary_topics: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    relevance_score: float = 0.5
    rationale: str = ""

    @field_validator("relevance_score")
    @classmethod
    def _clamp(cls, value: float) -> float:
        return max(0.0, min(1.0, float(value)))


class Entity(StrictModel):
    name: str
    type: EntityType = "other"


class EntityOutput(StrictModel):
    entities: list[Entity] = Field(default_factory=list)


class EventOutput(StrictModel):
    """Structured intelligence assessment for one development."""

    title: str
    summary: str
    what_happened: str
    who_is_involved: str
    where: str
    when: str
    why_it_matters: str
    what_changed: str
    potential_implications: str
    what_to_monitor: str
    category: str = "geopolitics"
    countries: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "medium"
    verified_facts: list[str] = Field(default_factory=list)
    reported_claims: list[str] = Field(default_factory=list)
    analytical_judgments: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    information_gaps: list[str] = Field(default_factory=list)


class ImplicationOutput(StrictModel):
    implications: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    watch_items: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "low"


class TrendSignal(StrictModel):
    signal: str
    direction: str = "stable"
    evidence: str = ""
    confidence: ConfidenceLevel = "low"


class TrendOutput(StrictModel):
    summary: str
    signals: list[TrendSignal] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)


class ConfidenceOutput(StrictModel):
    level: ConfidenceLevel = "low"
    score: float = 0.3
    rationale: str = ""
    evidence_strength: str = "limited"
    information_gaps: list[str] = Field(default_factory=list)

    @field_validator("score")
    @classmethod
    def _clamp(cls, value: float) -> float:
        return max(0.0, min(1.0, float(value)))
