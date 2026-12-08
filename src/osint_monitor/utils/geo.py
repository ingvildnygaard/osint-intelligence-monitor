"""Lightweight country/region detection for geographic tagging."""

from __future__ import annotations

import re

COUNTRY_REGION: dict[str, str] = {
    # Europe
    "Albania": "Europe",
    "Austria": "Europe",
    "Belarus": "Europe",
    "Belgium": "Europe",
    "Bosnia and Herzegovina": "Europe",
    "Bulgaria": "Europe",
    "Croatia": "Europe",
    "Cyprus": "Europe",
    "Czechia": "Europe",
    "Denmark": "Europe",
    "Estonia": "Europe",
    "Finland": "Europe",
    "France": "Europe",
    "Germany": "Europe",
    "Greece": "Europe",
    "Hungary": "Europe",
    "Iceland": "Europe",
    "Ireland": "Europe",
    "Italy": "Europe",
    "Kosovo": "Europe",
    "Latvia": "Europe",
    "Lithuania": "Europe",
    "Luxembourg": "Europe",
    "Moldova": "Europe",
    "Montenegro": "Europe",
    "Netherlands": "Europe",
    "North Macedonia": "Europe",
    "Norway": "Europe",
    "Poland": "Europe",
    "Portugal": "Europe",
    "Romania": "Europe",
    "Russia": "Europe",
    "Serbia": "Europe",
    "Slovakia": "Europe",
    "Slovenia": "Europe",
    "Spain": "Europe",
    "Sweden": "Europe",
    "Switzerland": "Europe",
    "Ukraine": "Europe",
    "United Kingdom": "Europe",
    # Middle East
    "Bahrain": "Middle East",
    "Egypt": "Middle East",
    "Iran": "Middle East",
    "Iraq": "Middle East",
    "Israel": "Middle East",
    "Jordan": "Middle East",
    "Kuwait": "Middle East",
    "Lebanon": "Middle East",
    "Oman": "Middle East",
    "Palestine": "Middle East",
    "Qatar": "Middle East",
    "Saudi Arabia": "Middle East",
    "Syria": "Middle East",
    "Turkey": "Middle East",
    "United Arab Emirates": "Middle East",
    "Yemen": "Middle East",
    # Africa
    "Algeria": "Africa",
    "Ethiopia": "Africa",
    "Kenya": "Africa",
    "Libya": "Africa",
    "Mali": "Africa",
    "Morocco": "Africa",
    "Niger": "Africa",
    "Nigeria": "Africa",
    "Somalia": "Africa",
    "South Africa": "Africa",
    "Sudan": "Africa",
    "Tunisia": "Africa",
    # Asia-Pacific
    "Afghanistan": "Asia-Pacific",
    "Australia": "Asia-Pacific",
    "Bangladesh": "Asia-Pacific",
    "China": "Asia-Pacific",
    "India": "Asia-Pacific",
    "Indonesia": "Asia-Pacific",
    "Japan": "Asia-Pacific",
    "Kazakhstan": "Asia-Pacific",
    "Malaysia": "Asia-Pacific",
    "Myanmar": "Asia-Pacific",
    "New Zealand": "Asia-Pacific",
    "North Korea": "Asia-Pacific",
    "Pakistan": "Asia-Pacific",
    "Philippines": "Asia-Pacific",
    "Singapore": "Asia-Pacific",
    "South Korea": "Asia-Pacific",
    "Taiwan": "Asia-Pacific",
    "Thailand": "Asia-Pacific",
    "Vietnam": "Asia-Pacific",
    # Americas
    "Argentina": "Americas",
    "Brazil": "Americas",
    "Canada": "Americas",
    "Chile": "Americas",
    "Colombia": "Americas",
    "Cuba": "Americas",
    "Haiti": "Americas",
    "Mexico": "Americas",
    "Peru": "Americas",
    "United States": "Americas",
    "Venezuela": "Americas",
}

_ALIASES = {
    "US": "United States",
    "U.S.": "United States",
    "USA": "United States",
    "United States of America": "United States",
    "UK": "United Kingdom",
    "Britain": "United Kingdom",
    "British": "United Kingdom",
    "Russia": "Russia",
    "Russian": "Russia",
    "China": "China",
    "Chinese": "China",
    "Ukraine": "Ukraine",
    "Ukrainian": "Ukraine",
}

_PATTERN = re.compile(
    r"\b("
    + "|".join(re.escape(name) for name in sorted(COUNTRY_REGION, key=len, reverse=True))
    + r")\b"
)


def countries_in(text: str) -> list[str]:
    """Return country names mentioned in text, best-effort and de-duplicated."""
    if not text:
        return []
    found: list[str] = []
    for match in _PATTERN.finditer(text):
        name = match.group(1)
        if name not in found:
            found.append(name)
    for alias, canonical in _ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", text) and canonical not in found:
            found.append(canonical)
    return found


def primary_country(text: str, default: str | None = None) -> tuple[str | None, str | None]:
    """Return ``(country, region)`` for the first mentioned country."""
    names = countries_in(text)
    if not names:
        return default, (COUNTRY_REGION.get(default) if default else None)
    country = names[0]
    return country, COUNTRY_REGION.get(country)


def region_of(country: str | None) -> str | None:
    return COUNTRY_REGION.get(country) if country else None
