# Architecture

This document describes how the OSINT Intelligence Monitoring platform is assembled, how
data moves from public sources to reports, and where the trust and security boundaries are.

## Design goals

1. **Local-first and free by default.** SQLite, the filesystem and a local Ollama model are
   sufficient. No cloud account or paid API key is required.
2. **Evidence before narrative.** Reports are generated from stored items. Empty or failed
   collection is reported as a gap, never filled with invented content.
3. **Deterministic core, optional AI.** Classification, entity extraction, clustering and
   scoring work without a model. AI enrichment is additive, schema-validated and labelled.
4. **Operable by one person.** One CLI, one dashboard, one database, one daily launchd job.
5. **Untrusted input by default.** Every collected page, feed entry and search result is
   treated as hostile data.

## Component map

```text
                    config/sources.yaml        config/topics.yaml
                            │                        │
                            ▼                        ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │ collectors/                                                      │
   │  RSS/Atom · HTML listings · OpenAlex · Crossref · arXiv          │
   │  HTTP client: retries, timeouts, per-host pacing, conditional GET│
   └───────────────────────────────┬──────────────────────────────────┘
                                   │ Article records
                                   ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │ normalisation and validation                                     │
   │  URL canonicalisation · content hash · dedupe · date plausibility│
   │  HTML stripping · language/country/topic assignment              │
   └───────────────────────────────┬──────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │ database/  SQLite in WAL mode (data/osint.db)                    │
   │  articles · sources · article_entities · events · event_articles │
   │  analyses · reports · pipeline_runs · source_health              │
   └───────────────┬───────────────────────────────┬──────────────────┘
                   │                               │
                   ▼                               ▼
   ┌───────────────────────────────┐   ┌──────────────────────────────┐
   │ intelligence/                 │   │ research/                    │
   │  rule classifier              │   │  GDELT · OpenAlex · Crossref │
   │  entity extraction            │   │  arXiv · DuckDuckGo ·        │
   │  event detection/clustering   │   │  Wikipedia · local corpus    │
   │  confidence and implications  │   │  article extraction (robots) │
   │  optional Ollama enrichment   │   └──────────────┬───────────────┘
   └───────────────┬───────────────┘                  │
                   │                                  │
                   ▼                                  ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │ reporting/                                                       │
   │  daily brief (15 sections) · weekly brief · Markdown/HTML/PDF    │
   │  archive: reports/<kind>/<YYYY-MM-DD>/                           │
   └───────────────────────────────┬──────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────┐
   │ dashboard/  13-page Streamlit application                        │
   │ scheduler/  daily orchestration + macOS launchd agent            │
   └──────────────────────────────────────────────────────────────────┘
```

## Package responsibilities

| Package | Responsibility |
|---|---|
| `osint_monitor.config` | Pydantic settings (`OSINT_*`), topic taxonomy loading and classification helpers |
| `osint_monitor.sources` | YAML source catalog models, validation and enabled-source selection |
| `osint_monitor.collectors` | Source-specific collection, HTTP behaviour, article normalisation, source health |
| `osint_monitor.database` | SQLite schema/migrations, records and the repository API |
| `osint_monitor.intelligence` | Classification, entities, clustering, event detection, confidence, implications, AI providers, pipeline |
| `osint_monitor.research` | Free search backends, result normalisation, bounded article extraction from the public web |
| `osint_monitor.reporting` | Daily/weekly brief assembly and Markdown/HTML/PDF export |
| `osint_monitor.dashboard` | Read-only Streamlit views over the repository |
| `osint_monitor.scheduler` | One daily cycle (`--run-now`), launchd-friendly entry point |
| `osint_monitor.utils` | Dates, hashing, dedupe, geography, logging, validation and prompt-injection defences |

## Data flow

### 1. Collection

`collectors.registry.collect_all` builds a collector per enabled source:

- `rss` / `atom` → `RssCollector` using `feedparser`
- `html` → `HtmlListingCollector` using bounded listing extraction
- `openalex`, `crossref`, `arxiv` → `AcademicCollector` with topic queries

API and SDMX **reference-data** sources in the catalog are registered for provenance and
future quantitative work but are not converted into news articles. This keeps the brief
focused on reporting rather than indicator dumps.

Each collector returns a `CollectionResult` with items, error, HTTP status and latency.
Failures are isolated: one broken feed never stops the run.

### 2. Normalisation and deduplication

- URLs are canonicalised (tracking parameters removed, fragments dropped, host lowercased).
- A stable article id is derived from the canonical URL/title and publication date.
- A content hash prevents re-inserting unchanged items.
- HTML is stripped; control characters and excessive whitespace are removed.
- Dates are parsed from feeds/APIs and **rejected when more than seven days in the
  future**. This defends timelines and charts against typo years such as 2116 or 2200
  found in Crossref metadata.
- Topics are assigned from `config/topics.yaml` using weighted keyword rules.
- Countries and regions are inferred with a curated location dictionary.

### 3. Storage

SQLite is used in WAL mode with foreign keys enabled. The repository opens a fresh
connection per operation, which keeps it safe under Streamlit's script reruns and the
scheduler. Schema creation is idempotent (`SCHEMA_VERSION = 1`).

| Table | Purpose |
|---|---|
| `sources` | Registry mirror, enabled flag, reliability, last success/failure |
| `articles` | Normalised public items; unique canonical URL; AI status and enrichment |
| `article_entities` | Extracted people, organisations, countries, locations and events |
| `events` | Clustered developments with significance and confidence |
| `event_articles` | Many-to-many evidence links |
| `analyses` | Validated AI/structured outputs (`summary`, `confidence`, `implications`, `event_brief`) with status and model |
| `reports` | Archive index for each generated Markdown/HTML/PDF bundle |
| `pipeline_runs` | Start/finish, status, statistics and error for each cycle |
| `source_health` | Per-source status, HTTP code, latency, item count and error |

### 4. Intelligence

1. **Classification** — rule-based scoring over title, summary and content. The best topic
   becomes `category`; all matches become `topics`.
2. **Entities** — transparent rules and dictionaries extract organisations, countries,
   locations, people and event terms.
3. **Event detection** — items are grouped by token/entity overlap, country and a bounded
   time window. Academic and news items are clustered separately.
4. **Significance** — combines cluster size, distinct sources, recency, topic weight and
   relevance.
5. **Confidence** — deterministic `low` / `medium` / `high` based on independent-source
   count and corroboration. It describes the reporting base, not the truth of a claim.
6. **AI enrichment (optional)** — local Ollama receives bounded, sanitised text wrapped in
   untrusted-data delimiters. JSON-schema constrained decoding is used, then Pydantic
   validation. Failures are recorded as `failed`/`skipped`; no text is fabricated.
7. **Implications and risks** — deterministic topic/country/severity rules provide a
   baseline. AI analyses, when present, are stored separately and labelled.

### 5. Reporting

`ReportGenerator` queries a bounded window (24 hours daily, 7 days weekly), excludes demo
rows, and assembles 15 sections:

1. Executive Summary
2. Key Intelligence Developments
3. Political Assessment
4. Economic Assessment
5. Security Assessment
6. Geopolitical Developments
7. Academic and Strategic Research
8. Regional Assessments
9. Emerging Trends
10. Risk Indicators
11. Potential Implications
12. Outlook
13. Alternative Scenarios
14. Information Gaps
15. Sources and References

Every development carries its source count, confidence and original links. AI-derived
passages are explicitly labelled. If a section has no evidence, it says so.

Exports are written to:

```text
reports/daily/YYYY-MM-DD/daily-YYYY-MM-DD.{md,html,pdf}
reports/weekly/YYYY-MM-DD/weekly-YYYY-MM-DD.{md,html,pdf}
```

PDF rendering uses `reportlab` with a Unicode-capable system font where available.

### 6. Dashboard

The Streamlit app is read-only over the repository. It shares cached data access through
`dashboard/data.py` and `dashboard/components.py`. Thirteen pages cover overview, news,
academic, political, economic, security and geopolitical monitoring, event analysis,
trends, daily reports, intelligence search, data explorer and system health.

### 7. Scheduling

`scripts/run_daily_pipeline.sh` resolves the checkout from its own location, exports a
predictable environment and runs `python -m osint_monitor.scheduler --run-now`. The
`install_scheduler.sh` script renders a per-user launchd plist with absolute paths,
installs it in `~/Library/LaunchAgents`, and loads it in `gui/$UID`. `RunAtLoad` is false;
the job fires at 07:00 local time. `check_scheduler.sh` and `remove_scheduler.sh` provide
status and clean removal.

## Failure and degradation model

| Failure | Behaviour |
|---|---|
| Feed/API unreachable | Recorded in `source_health`; other sources continue |
| Invalid/implausible date | Item stored with a rejected date rather than corrupting the timeline |
| Duplicate item | Ignored by canonical URL/content hash |
| Ollama unavailable | Collection and reports continue; AI fields marked unavailable/failed |
| Model returns invalid JSON | One retry, then recorded as failed; no fabricated text |
| No items in window | Report states insufficient information; no invented developments |
| Report export failure | Pipeline run is marked failed with the error in `pipeline_runs` |

## Security boundaries

- **SSRF defence:** article extraction only follows `http(s)` URLs whose DNS answers are
  public; loopback, private, link-local, multicast, reserved and unspecified addresses are
  rejected.
- **Robots and pacing:** extraction honours `robots.txt`, uses a descriptive user agent,
  per-host pacing and bounded response sizes.
- **Untrusted data:** collected text is stripped and wrapped in explicit delimiters before
  model use. Prompt-injection indicators are detected and flagged.
- **SQL:** parameterised statements. Dynamic SQL fragments are static internal column
  names, never user text.
- **Filesystem:** report titles are escaped, filenames are slugged, and exports stay within
  the configured reports directory.
- **Secrets:** only read from environment/`.env`; never logged or written to the database.
  `.env`, databases, logs, reports, keys and caches are git-ignored.
- **No code execution from content:** no `eval`, `exec`, `pickle`, shell invocation or
  unsafely loaded YAML in the runtime path.

## Resource profile

Verified on an Apple M2 with 8 GB RAM:

- SQLite database: tens of MB for hundreds of items.
- Local model: `qwen2.5-coder:3b` (~1.9 GB, 100% GPU through Metal).
- Collection: parallel but bounded (default 6 workers, 40 items/source).
- AI: bounded by `OSINT_AI_MAX_ARTICLES_PER_RUN` (20) and
  `OSINT_AI_MAX_EVENTS_PER_RUN` (3), with `num_ctx=4096` and `num_predict<=900`.
- Dashboard: cached repository reads; suitable for a laptop.

## Extension points

- Add a source in `config/sources.yaml`; add reliability/topic metadata in
  `research/source_registry.py`.
- Add a topic in `config/topics.yaml`; classification and dashboard filters pick it up.
- Add a collector in `collectors/` and register it in `collectors/registry.py`.
- Add a search backend in `research/search_provider.py`.
- Add an AI provider by implementing `intelligence.ai_provider.AIProvider`.
- Add a report section in `reporting/daily_report.py` and cover it in tests.

See [METHODOLOGY.md](METHODOLOGY.md), [DATA_SOURCES.md](DATA_SOURCES.md) and
[TESTING.md](TESTING.md) for the operational detail.
