"""Pydantic models for ``config/sources.yaml``."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, HttpUrl, field_validator


class SourceType(StrEnum):
    """How a source is consumed."""

    API = "api"
    RSS = "rss"
    ATOM = "atom"
    SDMX = "sdmx"
    HTML = "html"


class AuthType(StrEnum):
    """Authentication required to use a source."""

    NONE = "none"
    MAILTO = "mailto"
    API_KEY = "api_key"
    OAUTH = "oauth"


class SourceDefaults(BaseModel):
    timeout_seconds: int = Field(default=30, ge=1)
    min_poll_interval_minutes: int = Field(default=15, ge=1)
    user_agent: str = "OSINT-Intel-Platform/0.1"


class Source(BaseModel):
    """A single research source."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str
    category: str
    type: SourceType
    url: HttpUrl
    # Example request used by health checks when the base endpoint needs parameters.
    probe_url: HttpUrl | None = None
    # Extra HTTP headers required by the source (for example SDMX Accept headers).
    headers: dict[str, str] = Field(default_factory=dict)
    auth: AuthType = AuthType.NONE
    documentation: HttpUrl | None = None
    rate_limit: str | None = None
    poll_interval_minutes: int = Field(default=60, ge=1)
    enabled: bool = True
    notes: str | None = None

    @field_validator("id")
    @classmethod
    def _lowercase_id(cls, value: str) -> str:
        if value != value.lower():
            raise ValueError("source id must be lowercase")
        return value


class SourceCatalog(BaseModel):
    """The complete, validated source catalog."""

    version: int = Field(default=1, ge=1)
    defaults: SourceDefaults = Field(default_factory=SourceDefaults)
    sources: list[Source]

    @field_validator("sources")
    @classmethod
    def _unique_ids(cls, sources: list[Source]) -> list[Source]:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for source in sources:
            if source.id in seen:
                duplicates.add(source.id)
            seen.add(source.id)
        if duplicates:
            raise ValueError(f"duplicate source ids: {sorted(duplicates)}")
        return sources

    @property
    def enabled_sources(self) -> list[Source]:
        return [source for source in self.sources if source.enabled]
