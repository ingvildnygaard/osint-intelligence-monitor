# Data Sources

The platform uses a curated catalog of public, no-cost sources. The machine-readable
definition is [`config/sources.yaml`](config/sources.yaml), with operational metadata in
[`src/osint_monitor/research/source_registry.py`](src/osint_monitor/research/source_registry.py).
A detailed live-probe record from 2026-12-06 is in
[`docs/RESEARCH_SOURCES.md`](docs/RESEARCH_SOURCES.md).

**Catalog verified:** 2026-12-06 · **Entries:** 59 · **Enabled:** 55 · **Collected in the
verified run (2026-12-07):** 38 sources · **Items stored:** 798.

## What is collected

Not every catalog entry is a news feed. Two classes are distinguished:

- **Article sources** — RSS, Atom, HTML listings and the OpenAlex/Crossref/arXiv academic
  APIs. These produce records in `articles` and feed clustering and reports.
- **Reference-data endpoints** — SDMX/API sources such as IMF, World Bank, OECD, Eurostat,
  ECB data, BIS statistics, UN Comtrade and UNHCR. They are registered with access details
  and topics for provenance and future quantitative analysis, but they are **not**
  converted into pseudo-news. The brief is built from reporting, not indicator dumps.

The search layer can additionally query GDELT, OpenAlex, Crossref, arXiv, DuckDuckGo,
Wikipedia and the local corpus. GDELT and the academic APIs have dedicated providers;
DuckDuckGo is experimental and may be rate-limited.

## Source catalog

### Scholarly (7)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| OpenAlex | `openalex` | API | `mailto` (polite pool) | yes |
| Crossref | `crossref` | API | `mailto` (polite pool) | yes |
| arXiv | `arxiv` | API | none | yes |
| Europe PMC | `europe-pmc` | API | none | yes |
| DOAJ | `doaj` | API | none | yes |
| OpenAIRE | `openaire` | API | none | yes |
| Semantic Scholar | `semantic-scholar` | API | none | yes |

### EU, multilateral and institutional (16)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| European Commission press corner | `ec-presscorner` | RSS | none | yes |
| European Parliament press releases | `europarl-press` | RSS | none | yes |
| Council of the EU press releases | `consilium` | HTML | none | yes |
| European External Action Service | `eeas` | HTML | none | yes |
| NATO news | `nato` | HTML | none | yes |
| UN News | `un-news` | RSS | none | yes |
| UN Meetings Coverage and Press Releases | `un-press` | RSS | none | yes |
| IAEA top stories | `iaea` | RSS | none | yes |
| WHO news | `who-news` | RSS | none | yes |
| IMF Data (SDMX) | `imf-data` | SDMX | none | yes* |
| World Bank Indicators API | `worldbank-data` | API | none | yes* |
| World Bank Search API (news) | `worldbank-search` | API | none | yes* |
| OECD Data Explorer (SDMX) | `oecd-data` | SDMX | none | yes* |
| OECD newsroom | `oecd-news` | HTML | none | yes |
| Eurostat API | `eurostat` | API | none | yes* |
| UN SDG API | `un-sdg` | API | none | yes* |

`*` Reference-data endpoint, not an article collector.

### National government (7)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| US Department of State press releases | `state-dept` | RSS | none | no |
| The White House news | `whitehouse-news` | RSS | none | yes |
| The White House presidential actions | `whitehouse-actions` | RSS | none | yes |
| GOV.UK news and communications | `govuk-news` | Atom | none | yes |
| UK FCDO announcements | `govuk-fcdo` | Atom | none | yes |
| US Federal Register | `federal-register` | API | none | yes* |
| CISA cybersecurity advisories | `cisa-advisories` | RSS | none | yes |

### Central banks and economic institutions (6)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| European Central Bank press | `ecb-press` | RSS | none | yes |
| ECB Data Portal API | `ecb-data` | SDMX | none | yes* |
| Federal Reserve Board press releases | `fed-press` | RSS | none | yes |
| Bank of England news | `boe-news` | RSS | none | yes |
| BIS media releases | `bis-press` | RSS | none | yes |
| BIS Statistics API | `bis-data` | SDMX | none | yes* |

### Think tanks and research institutes (8)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| SIPRI | `sipri` | RSS | none | yes |
| European Council on Foreign Relations | `ecfr` | RSS | none | yes |
| CSIS | `csis` | RSS | none | yes |
| Bruegel | `bruegel` | RSS | none | yes |
| Carnegie Endowment for International Peace | `carnegie` | HTML | none | yes |
| Institute for the Study of War | `isw` | HTML | none | yes |
| Chatham House | `chatham-house` | HTML | none | no |
| RAND Corporation | `rand` | Atom | none | no |

### Specialist media (11)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| Bellingcat | `bellingcat` | RSS | none | yes |
| DFRLab | `dfrlab` | RSS | none | yes |
| Meduza (English) | `meduza` | RSS | none | yes |
| The Moscow Times | `moscow-times` | RSS | none | yes |
| The Kyiv Independent | `kyiv-independent` | RSS | none | yes |
| Al Jazeera English | `aljazeera` | RSS | none | yes |
| BBC World News | `bbc-world` | RSS | none | yes |
| Krebs on Security | `krebs` | RSS | none | yes |
| The Record | `the-record` | RSS | none | yes |
| BleepingComputer | `bleepingcomputer` | RSS | none | yes |
| SANS Internet Storm Center | `sans-isc` | RSS | none | yes |

### Data and search backends (4)

| Source | ID | Access | Auth | Enabled |
|---|---|---|---|---|
| GDELT DOC 2.0 | `gdelt` | API | none | yes* |
| UNHCR Refugee Data API | `unhcr` | API | none | yes* |
| UN Comtrade | `comtrade` | API | none | yes* |
| ReliefWeb API | `reliefweb` | API | none | no |

## Disabled sources and why

| Source | Reason |
|---|---|
| `state-dept` | HTTP 403 to non-browser clients; disabled to respect bot protection |
| `chatham-house` | Bot protection; no compliant fetch strategy selected |
| `rand` | Feed empty at verification time |
| `reliefweb` | Requires allowlisting/contact with the provider |

Disabled entries stay in the catalog so the decision is documented and reversible. Enable
one by setting `enabled: true` and re-running `osint init`.

## Access rules and etiquette

- A descriptive user agent is sent on every request:
  `OSINT-Intel-Platform/0.1 (research; contact in OSINT_CONTACT_EMAIL)`.
- OpenAlex and Crossref receive a `mailto` when `OSINT_CONTACT_EMAIL` is set. Please set it
  to your own contact address before heavy use.
- Requests use bounded timeouts, retries with exponential backoff, per-host pacing and
  conditional requests where supported.
- Article extraction follows `robots.txt` and never follows private/loopback addresses.
- No authentication, cookies, paywalls or access-control circumvention is used.
- Content is stored for research/monitoring. Copyright remains with the publisher; links
  to the original are always preserved.
- No paid API keys are required. `FRED_API_KEY`, `GOVINFO_API_KEY` and `OSINT_COMTRADE_KEY`
  are optional and only improve limits where a source supports them.

## Verification method

1. `python scripts/check_sources.py` validates the catalog schema and URL syntax.
2. `python scripts/check_sources.py --live` probes enabled URLs, records HTTP status,
   latency and feed entry counts.
3. `osint health` probes the registry and writes `source_health` rows.
4. `osint collect` records actual item counts per source. The 2026-12-07 run stored 798
   items from 38 sources; the remainder were reachable but returned no new items in the
   window, or are reference-data endpoints.

## Re-verifying

```bash
.venv/bin/python scripts/check_sources.py --live
.venv/bin/python -m osint_monitor.cli health
.venv/bin/python -m osint_monitor.cli collect --no-ai
```

If a source changes its URL, update `config/sources.yaml`, run `osint init` to sync the
registry, then re-check. Record the change in this document and in
`DEVELOPMENT_PROGRESS.md`.
