"""Source registry: enrich configured sources with operational metadata."""

from __future__ import annotations

from typing import Any

from osint_monitor.database.models import SourceRecord
from osint_monitor.sources import Source, SourceCatalog

# Country / topic / reliability metadata for every configured source.
# ``topics`` are stable ids from config/topics.yaml.
SOURCE_METADATA: dict[str, dict[str, Any]] = {
    "openalex": {"country": "Global", "topics": ["strategic_studies"], "reliability": "high"},
    "crossref": {"country": "Global", "topics": ["strategic_studies"], "reliability": "high"},
    "arxiv": {
        "country": "Global",
        "topics": ["cybersecurity", "strategic_studies"],
        "reliability": "high",
    },
    "europe-pmc": {"country": "Global", "topics": ["conflict_instability"], "reliability": "high"},
    "doaj": {"country": "Global", "topics": ["strategic_studies"], "reliability": "high"},
    "openaire": {"country": "Global", "topics": ["strategic_studies"], "reliability": "high"},
    "semantic-scholar": {
        "country": "Global",
        "topics": ["strategic_studies"],
        "reliability": "high",
    },
    "ec-presscorner": {
        "country": "European Union",
        "topics": ["institutional", "international_relations"],
        "reliability": "high",
    },
    "europarl-press": {
        "country": "European Union",
        "topics": ["institutional", "political_development"],
        "reliability": "high",
    },
    "consilium": {
        "country": "European Union",
        "topics": ["institutional", "international_relations"],
        "reliability": "high",
    },
    "eeas": {
        "country": "European Union",
        "topics": ["international_relations", "geopolitics"],
        "reliability": "high",
    },
    "nato": {
        "country": "International",
        "topics": ["defence_security", "geopolitics"],
        "reliability": "high",
    },
    "un-news": {
        "country": "International",
        "topics": ["international_relations", "conflict_instability"],
        "reliability": "high",
    },
    "un-press": {
        "country": "International",
        "topics": ["international_relations"],
        "reliability": "high",
    },
    "iaea": {
        "country": "International",
        "topics": ["energy_security", "defence_security"],
        "reliability": "high",
    },
    "who-news": {"country": "International", "topics": ["institutional"], "reliability": "high"},
    "state-dept": {
        "country": "United States",
        "topics": ["international_relations", "geopolitics"],
        "reliability": "high",
    },
    "whitehouse-news": {
        "country": "United States",
        "topics": ["political_development", "geopolitics"],
        "reliability": "high",
    },
    "whitehouse-actions": {
        "country": "United States",
        "topics": ["political_development", "political_economy"],
        "reliability": "high",
    },
    "govuk-news": {
        "country": "United Kingdom",
        "topics": ["political_development", "economic"],
        "reliability": "high",
    },
    "govuk-fcdo": {
        "country": "United Kingdom",
        "topics": ["international_relations"],
        "reliability": "high",
    },
    "federal-register": {
        "country": "United States",
        "topics": ["political_development", "political_economy"],
        "reliability": "high",
    },
    "cisa-advisories": {
        "country": "United States",
        "topics": ["cybersecurity"],
        "reliability": "high",
    },
    "ecb-press": {
        "country": "European Union",
        "topics": ["political_economy", "economic"],
        "reliability": "high",
    },
    "ecb-data": {
        "country": "European Union",
        "topics": ["economic", "political_economy"],
        "reliability": "high",
    },
    "fed-press": {
        "country": "United States",
        "topics": ["political_economy", "economic"],
        "reliability": "high",
    },
    "boe-news": {
        "country": "United Kingdom",
        "topics": ["political_economy", "economic"],
        "reliability": "high",
    },
    "bis-press": {
        "country": "International",
        "topics": ["economic", "political_economy"],
        "reliability": "high",
    },
    "bis-data": {"country": "International", "topics": ["economic"], "reliability": "high"},
    "imf-data": {
        "country": "International",
        "topics": ["economic", "political_economy"],
        "reliability": "high",
    },
    "worldbank-data": {"country": "International", "topics": ["economic"], "reliability": "high"},
    "worldbank-search": {
        "country": "International",
        "topics": ["economic", "institutional"],
        "reliability": "high",
    },
    "oecd-data": {"country": "International", "topics": ["economic"], "reliability": "high"},
    "oecd-news": {
        "country": "International",
        "topics": ["economic", "institutional"],
        "reliability": "high",
    },
    "eurostat": {"country": "European Union", "topics": ["economic"], "reliability": "high"},
    "un-sdg": {
        "country": "International",
        "topics": ["economic", "institutional"],
        "reliability": "high",
    },
    "sipri": {
        "country": "Sweden",
        "topics": ["defence_security", "strategic_studies"],
        "reliability": "high",
    },
    "ecfr": {
        "country": "European Union",
        "topics": ["geopolitics", "international_relations"],
        "reliability": "medium-high",
    },
    "csis": {
        "country": "United States",
        "topics": ["defence_security", "geopolitics"],
        "reliability": "medium-high",
    },
    "bruegel": {
        "country": "European Union",
        "topics": ["political_economy", "economic"],
        "reliability": "medium-high",
    },
    "carnegie": {
        "country": "United States",
        "topics": ["geopolitics", "international_relations"],
        "reliability": "medium-high",
    },
    "isw": {
        "country": "United States",
        "topics": ["conflict_instability", "defence_security"],
        "reliability": "medium-high",
    },
    "chatham-house": {
        "country": "United Kingdom",
        "topics": ["geopolitics", "strategic_studies"],
        "reliability": "medium-high",
    },
    "rand": {
        "country": "United States",
        "topics": ["strategic_studies", "defence_security"],
        "reliability": "medium-high",
    },
    "bellingcat": {
        "country": "International",
        "topics": ["conflict_instability", "cybersecurity"],
        "reliability": "medium-high",
    },
    "dfrlab": {
        "country": "United States",
        "topics": ["cybersecurity", "conflict_instability"],
        "reliability": "medium-high",
    },
    "meduza": {
        "country": "Russia",
        "topics": ["political_development", "conflict_instability"],
        "reliability": "medium",
    },
    "moscow-times": {
        "country": "Russia",
        "topics": ["political_development", "conflict_instability"],
        "reliability": "medium",
    },
    "kyiv-independent": {
        "country": "Ukraine",
        "topics": ["conflict_instability", "geopolitics"],
        "reliability": "medium-high",
    },
    "aljazeera": {
        "country": "Qatar",
        "topics": ["conflict_instability", "international_relations"],
        "reliability": "medium",
    },
    "bbc-world": {
        "country": "United Kingdom",
        "topics": ["international_relations", "conflict_instability"],
        "reliability": "high",
    },
    "krebs": {
        "country": "United States",
        "topics": ["cybersecurity"],
        "reliability": "medium-high",
    },
    "the-record": {
        "country": "United States",
        "topics": ["cybersecurity"],
        "reliability": "medium-high",
    },
    "bleepingcomputer": {
        "country": "United States",
        "topics": ["cybersecurity"],
        "reliability": "medium",
    },
    "sans-isc": {
        "country": "United States",
        "topics": ["cybersecurity"],
        "reliability": "medium-high",
    },
    "gdelt": {
        "country": "Global",
        "topics": ["international_relations", "conflict_instability"],
        "reliability": "medium",
    },
    "unhcr": {
        "country": "International",
        "topics": ["conflict_instability"],
        "reliability": "high",
    },
    "comtrade": {
        "country": "International",
        "topics": ["trade_supply_chain", "economic"],
        "reliability": "high",
    },
    "reliefweb": {
        "country": "International",
        "topics": ["conflict_instability"],
        "reliability": "high",
    },
}

_MEDIA_CATEGORIES = {"media", "news"}
_ACADEMIC_CATEGORIES = {"scholarly", "academic"}


def article_category(source: Source) -> str:
    """Map a catalog category to the article category used by the platform."""
    if source.category in _ACADEMIC_CATEGORIES:
        return "academic"
    if source.category in _MEDIA_CATEGORIES:
        return "news"
    if source.category == "government":
        return "government"
    if source.category == "think_tank":
        return "think_tank"
    if source.category == "data":
        return "data"
    return "institutional"


def build_source_record(source: Source) -> SourceRecord:
    """Build a database registry row from a catalog source."""
    metadata = SOURCE_METADATA.get(source.id, {})
    return SourceRecord(
        id=source.id,
        name=source.name,
        category=source.category,
        type=source.type.value,
        url=str(source.url),
        country=metadata.get("country"),
        topics=list(metadata.get("topics", [])),
        reliability=metadata.get("reliability", "medium"),
        status="active" if source.enabled else "disabled",
        enabled=source.enabled,
        notes=source.notes,
    )


def build_registry(catalog: SourceCatalog) -> list[SourceRecord]:
    return [build_source_record(source) for source in catalog.sources]


class SourceRegistry:
    """In-memory registry with lookups over the configured catalog."""

    def __init__(self, catalog: SourceCatalog) -> None:
        self.catalog = catalog
        self._by_id = {source.id: source for source in catalog.sources}

    def get(self, source_id: str) -> Source | None:
        return self._by_id.get(source_id)

    def enabled(self) -> list[Source]:
        return self.catalog.enabled_sources

    def by_category(self, category: str) -> list[Source]:
        return [source for source in self.catalog.sources if source.category == category]

    def with_type(self, source_type: str) -> list[Source]:
        return [source for source in self.catalog.sources if source.type.value == source_type]
