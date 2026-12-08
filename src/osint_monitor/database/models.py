"""Validated data models used across collectors, storage and reporting."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ArticleCategory = Literal[
    "news",
    "academic",
    "government",
    "institutional",
    "think_tank",
    "data",
    "web",
    "reference",
    "demo",
]
AIStatus = Literal["pending", "processed", "failed", "skipped"]
SourceStatus = Literal["active", "degraded", "disabled", "unknown"]


class Article(BaseModel):
    """A normalised public publication."""

    id: str
    source_id: str
    source_name: str
    category: ArticleCategory
    title: str
    url: str
    canonical_url: str | None = None
    author: str | None = None
    published_at: str | None = None
    fetched_at: str
    summary: str | None = None
    content: str | None = None
    language: str = "en"
    country: str | None = None
    region: str | None = None
    doi: str | None = None
    journal: str | None = None
    open_access: bool = False
    full_text_url: str | None = None
    topics: list[str] = Field(default_factory=list)
    relevance_score: float = 0.0
    ai_status: AIStatus = "pending"
    content_hash: str | None = None
    is_demo: bool = False
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class SourceRecord(BaseModel):
    """Registry entry for a configured source."""

    id: str
    name: str
    category: str
    type: str
    url: str
    country: str | None = None
    topics: list[str] = Field(default_factory=list)
    reliability: str = "unrated"
    status: SourceStatus = "unknown"
    enabled: bool = True
    last_checked: str | None = None
    last_success: str | None = None
    consecutive_failures: int = 0
    notes: str | None = None


class EntityRecord(BaseModel):
    """A named entity attached to an article."""

    name: str
    type: str = "other"


class EventRecord(BaseModel):
    """A cluster of publications describing the same development."""

    id: str
    title: str
    summary: str | None = None
    category: str = "geopolitics"
    region: str | None = None
    country: str | None = None
    first_seen: str
    last_seen: str
    article_count: int = 0
    significance: float = 0.0
    confidence: str = "low"
    is_demo: bool = False
    created_at: str | None = None
    updated_at: str | None = None


class AnalysisRecord(BaseModel):
    """A structured AI (or deterministic) analysis output."""

    article_id: str | None = None
    event_id: str | None = None
    kind: str
    payload: dict[str, Any]
    model: str | None = None
    status: str = "processed"
    created_at: str | None = None


class ReportRecord(BaseModel):
    """A generated intelligence report."""

    id: str
    report_date: str
    kind: Literal["daily", "weekly", "manual"] = "daily"
    title: str
    markdown_path: str | None = None
    html_path: str | None = None
    pdf_path: str | None = None
    created_at: str
    stats: dict[str, Any] = Field(default_factory=dict)


class PipelineRun(BaseModel):
    """A single end-to-end collection/analysis run."""

    id: str
    started_at: str
    finished_at: str | None = None
    status: str = "running"
    stats: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class SourceHealth(BaseModel):
    """Result of a source health probe."""

    source_id: str
    checked_at: str
    status: str
    http_status: int | None = None
    latency_ms: int | None = None
    items: int = 0
    error: str | None = None
