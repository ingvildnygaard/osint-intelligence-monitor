"""Load and validate the research-source catalog from YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from osint_monitor.config import PROJECT_ROOT
from osint_monitor.sources.models import SourceCatalog

DEFAULT_CATALOG_PATH = PROJECT_ROOT / "config" / "sources.yaml"


class SourceCatalogError(RuntimeError):
    """Raised when the source catalog is missing or invalid."""


def load_catalog(path: Path | str | None = None) -> SourceCatalog:
    """Load ``config/sources.yaml`` and return a validated catalog."""
    catalog_path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    if not catalog_path.is_file():
        raise SourceCatalogError(f"source catalog not found: {catalog_path}")

    try:
        raw: Any = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:  # pragma: no cover - depends on invalid input
        raise SourceCatalogError(f"invalid YAML in {catalog_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise SourceCatalogError(f"{catalog_path} must contain a YAML mapping")

    try:
        return SourceCatalog.model_validate(raw)
    except ValidationError as exc:
        raise SourceCatalogError(f"invalid source catalog {catalog_path}:\n{exc}") from exc
