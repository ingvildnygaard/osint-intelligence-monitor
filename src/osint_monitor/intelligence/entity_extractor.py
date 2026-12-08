"""Named-entity extraction with a deterministic baseline and optional AI."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from osint_monitor.database.models import Article
from osint_monitor.intelligence.ai_provider import AIProvider
from osint_monitor.intelligence.prompts import SYSTEM_PROMPT, wrap_untrusted
from osint_monitor.intelligence.schemas import Entity, EntityOutput
from osint_monitor.utils.geo import COUNTRY_REGION

ORGANISATION_SUFFIXES = (
    "Ministry",
    "Department",
    "Commission",
    "Council",
    "Bank",
    "Agency",
    "Organization",
    "Organisation",
    "University",
    "Institute",
    "Committee",
    "Alliance",
    "Parliament",
    "Assembly",
    "Court",
    "Fund",
    "Office",
    "Bureau",
    "Authority",
    "Forces",
    "Army",
    "Navy",
    "Police",
    "Service",
    "Group",
    "Corporation",
    "Company",
    "Party",
    "Union",
    "Association",
    "Centre",
    "Center",
)

KNOWN_ORGANISATIONS = {
    "NATO",
    "UN",
    "EU",
    "IMF",
    "WHO",
    "WTO",
    "OPEC",
    "OSCE",
    "IAEA",
    "ECB",
    "BIS",
    "OECD",
    "CISA",
    "FSB",
    "GRU",
    "G7",
    "G20",
    "BRICS",
    "ASEAN",
    "African Union",
    "World Bank",
    "European Commission",
    "European Parliament",
    "United Nations",
    "Security Council",
    "Red Cross",
}

STOPWORDS = {
    "The",
    "This",
    "That",
    "These",
    "Those",
    "However",
    "Meanwhile",
    "According",
    "Reuters",
    "Associated",
    "Press",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
}

_ORG_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z&.'-]*\s+){0,5}(?:" + "|".join(ORGANISATION_SUFFIXES) + r")\b"
)
_PERSON_RE = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b")
_ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}\b")


@dataclass
class EntityAnalysis:
    entities: list[Entity]
    method: str
    status: str = "processed"
    error: str | None = None
    extra: dict[str, Any] | None = None


def rule_based_entities(text: str, *, limit: int = 20) -> list[Entity]:
    """Extract entities using transparent patterns and curated lists."""
    if not text:
        return []
    found: Counter[tuple[str, str]] = Counter()

    for country in COUNTRY_REGION:
        if re.search(rf"\b{re.escape(country)}\b", text):
            found[(country, "country")] += 1

    for match in _ORG_RE.finditer(text):
        name = match.group(0).strip(" .,'")
        if len(name) > 5:
            found[(name, "organization")] += 1

    for acronym in _ACRONYM_RE.findall(text):
        if acronym in KNOWN_ORGANISATIONS:
            found[(acronym, "organization")] += 1

    for match in _PERSON_RE.finditer(text):
        name = match.group(0)
        tokens = name.split()
        if any(token in STOPWORDS for token in tokens):
            continue
        if any(name.endswith(suffix) for suffix in ORGANISATION_SUFFIXES):
            continue
        if name in COUNTRY_REGION:
            continue
        found[(name, "person")] += 1

    ranked = sorted(found.items(), key=lambda item: (-item[1], item[0][0]))
    entities: list[Entity] = []
    seen: set[str] = set()
    for (name, kind), _count in ranked:
        if name in seen:
            continue
        seen.add(name)
        entities.append(Entity(name=name, type=kind))  # type: ignore[arg-type]
        if len(entities) >= limit:
            break
    return entities


class EntityExtractor:
    """Entity extraction with deterministic baseline plus optional AI enrichment."""

    def __init__(self, provider: AIProvider | None = None) -> None:
        self.provider = provider

    def extract(self, text: str) -> EntityAnalysis:
        return EntityAnalysis(entities=rule_based_entities(text), method="rule_based")

    def extract_article(self, article: Article, *, use_ai: bool = False) -> EntityAnalysis:
        text = " ".join(
            filter(None, [article.title, article.summary, (article.content or "")[:3000]])
        )
        baseline = self.extract(text)
        if not use_ai or self.provider is None:
            return baseline
        prompt = (
            "Extract the named entities that are explicitly present in the source. "
            "Use types: person, organization, country, location, event, other. "
            "Return at most 10 of the most important entities. "
            "Do not infer entities that are not written in the text.\n\n"
            + wrap_untrusted(text, label=article.source_name, max_chars=1200)
        )
        try:
            output = self.provider.generate_structured(
                prompt, EntityOutput, system=SYSTEM_PROMPT, max_tokens=900
            )
        except Exception as exc:
            return EntityAnalysis(
                entities=baseline.entities,
                method="rule_based",
                status="failed",
                error=str(exc),
            )
        merged = {entity.name: entity for entity in baseline.entities}
        for entity in output.entities:
            merged.setdefault(entity.name, entity)
        return EntityAnalysis(entities=list(merged.values())[:25], method="ai")
