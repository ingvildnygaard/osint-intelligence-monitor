"""Load and query the topic taxonomy in ``config/topics.yaml``."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from osint_monitor.config.settings import PROJECT_ROOT

DEFAULT_TOPICS_PATH = PROJECT_ROOT / "config" / "topics.yaml"

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9'-]*")


class Topic(BaseModel):
    """A single intelligence topic."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str
    description: str = ""
    keywords: list[str] = Field(default_factory=list)

    def score(self, text_lower: str) -> int:
        """Return the number of keyword hits for this topic in already-lowercased text."""
        score = 0
        for keyword in self.keywords:
            if " " in keyword:
                if keyword in text_lower:
                    score += 1
            elif re.search(rf"\b{re.escape(keyword)}\b", text_lower):
                score += 1
        return score


class TopicCatalog(BaseModel):
    """The complete taxonomy."""

    version: int = 1
    topics: list[Topic]

    def classify(self, text: str, *, max_topics: int = 3) -> list[str]:
        """Return the best-matching topic ids, most relevant first.

        The classifier is deliberately transparent: it counts keyword hits and
        returns the topics with the highest score. It never invents a topic when
        there is no lexical evidence.
        """
        lowered = text.lower()
        scored = [(topic.id, topic.score(lowered)) for topic in self.topics]
        hits = [(topic_id, score) for topic_id, score in scored if score > 0]
        hits.sort(key=lambda item: (-item[1], item[0]))
        return [topic_id for topic_id, _ in hits[:max_topics]]

    def get(self, topic_id: str) -> Topic | None:
        return next((topic for topic in self.topics if topic.id == topic_id), None)

    def label(self, topic_id: str) -> str:
        topic = self.get(topic_id)
        return topic.label if topic else topic_id.replace("_", " ").title()

    @property
    def ids(self) -> list[str]:
        return [topic.id for topic in self.topics]

    def academic_queries(self, topic_id: str) -> list[str]:
        """Search phrases for academic providers."""
        topic = self.get(topic_id)
        if topic is None:
            return [topic_id.replace("_", " ")]
        queries = [topic.label.lower()]
        queries.extend(keyword for keyword in topic.keywords if " " in keyword)
        return queries


class TopicCatalogError(RuntimeError):
    """Raised when the taxonomy is missing or invalid."""


def load_topics(path: Path | str | None = None) -> TopicCatalog:
    """Load and validate the topic taxonomy."""
    topics_path = Path(path) if path is not None else DEFAULT_TOPICS_PATH
    if not topics_path.is_file():
        raise TopicCatalogError(f"topic catalog not found: {topics_path}")
    try:
        raw: Any = yaml.safe_load(topics_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:  # pragma: no cover - invalid input
        raise TopicCatalogError(f"invalid YAML in {topics_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise TopicCatalogError(f"{topics_path} must contain a YAML mapping")
    try:
        catalog = TopicCatalog.model_validate(raw)
    except ValidationError as exc:
        raise TopicCatalogError(f"invalid topic catalog {topics_path}:\n{exc}") from exc
    seen: set[str] = set()
    for topic in catalog.topics:
        if topic.id in seen:
            raise TopicCatalogError(f"duplicate topic id: {topic.id}")
        seen.add(topic.id)
    return catalog
