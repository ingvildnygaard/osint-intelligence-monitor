"""Research-source catalog: typed models and YAML loader."""

from __future__ import annotations

from osint_monitor.sources.loader import load_catalog
from osint_monitor.sources.models import Source, SourceCatalog

__all__ = ["Source", "SourceCatalog", "load_catalog"]
