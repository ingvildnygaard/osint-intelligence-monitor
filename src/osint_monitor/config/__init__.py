"""Configuration package: runtime settings and topic taxonomy."""

from __future__ import annotations

from osint_monitor.config.settings import (
    PROJECT_ROOT,
    Settings,
    load_settings,
)
from osint_monitor.config.topics import (
    Topic,
    TopicCatalog,
    TopicCatalogError,
    load_topics,
)

__all__ = [
    "PROJECT_ROOT",
    "Settings",
    "Topic",
    "TopicCatalog",
    "TopicCatalogError",
    "load_settings",
    "load_topics",
]
