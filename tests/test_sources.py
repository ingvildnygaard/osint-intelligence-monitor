"""Tests for the research-source catalog."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from osint_monitor.sources import Source, SourceCatalog, load_catalog
from osint_monitor.sources.loader import SourceCatalogError
from osint_monitor.sources.loader import load_catalog as loader


def test_default_catalog_loads() -> None:
    catalog = load_catalog()
    assert catalog.version == 1
    assert len(catalog.sources) >= 25
    assert len(catalog.enabled_sources) >= 20
    assert {source.category for source in catalog.sources} >= {
        "scholarly",
        "institutional",
        "government",
        "central_bank",
        "think_tank",
    }


def test_catalog_ids_are_unique() -> None:
    catalog = load_catalog()
    ids = [source.id for source in catalog.sources]
    assert len(ids) == len(set(ids))


def test_duplicate_ids_rejected() -> None:
    source = {
        "id": "duplicate",
        "name": "One",
        "category": "scholarly",
        "type": "api",
        "url": "https://example.org",
    }
    with pytest.raises(ValidationError):
        SourceCatalog.model_validate({"sources": [source, {**source, "name": "Two"}]})


def test_uppercase_id_rejected() -> None:
    with pytest.raises(ValidationError):
        Source.model_validate(
            {
                "id": "NotLowercase",
                "name": "Test",
                "category": "scholarly",
                "type": "api",
                "url": "https://example.org",
            }
        )


def test_missing_catalog_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.yaml"
    with pytest.raises(SourceCatalogError):
        loader(missing)
