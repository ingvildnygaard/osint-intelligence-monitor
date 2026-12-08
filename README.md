# OSINT Intelligence Monitoring & Daily Reporting Platform

A local-first, source-cited OSINT platform for monitoring public research, policy, news and
security sources, clustering related reporting into developments, and producing a daily
intelligence brief in Markdown, HTML and PDF.

**Repository:** <https://github.com/ingvildnygaard/osint-intelligence-monitor>

The platform runs entirely on a local machine. Local AI through
[Ollama](https://ollama.com/) is optional and is never replaced with fabricated text when
inference is unavailable. No paid API key is required for the default configuration.

![Intelligence overview](docs/screenshots/01-overview.png)

## What it does

- **Collects** from a curated catalog of **59 public sources** (55 enabled), including
  governments, central banks, EU/NATO/UN bodies, research institutes, scholarly APIs and
  specialist media. The verified run stored items from **38 sources**; the remaining
  entries are reference-data endpoints or returned no new items in the window.
- **Normalises and deduplicates** articles using canonical URLs and content hashes, and
  rejects implausible dates from bad source metadata.
- **Classifies** items against a 12-topic taxonomy and extracts entities with transparent
  rule-based methods. Local-model enrichment is additive and schema-validated.
- **Clusters** related reporting into events, with source counts, significance and
  confidence labels.
- **Generates a 15-section daily brief** containing only collected information. Every
  development cites its original sources, and analytical judgments are labelled.
- **Archives** Markdown, HTML and PDF exports by date (`reports/daily/YYYY-MM-DD/`).
- **Provides a 13-page Streamlit dashboard** for monitoring, event analysis, search,
  trends, reports and system health.
- **Runs daily at 07:00 local time** through a per-user macOS launchd agent.

## Dashboard

| Overview | News monitoring |
|---|---|
| ![Overview](docs/screenshots/01-overview.png) | ![News](docs/screenshots/02-news-monitoring.png) |

| Event analysis | Daily reports |
|---|---|
| ![Events](docs/screenshots/03-event-analysis.png) | ![Reports](docs/screenshots/04-daily-reports.png) |

| System health | Intelligence search |
|---|---|
| ![Health](docs/screenshots/05-system-health.png) | ![Search](docs/screenshots/06-intelligence-search.png) |

The dashboard pages are: Overview, News Monitoring, Academic Research, Political
Intelligence, Economic Intelligence, Security Monitoring, Geopolitical Monitoring, Event
Analysis, Trend Analysis, Daily Reports, Intelligence Search, Data Explorer and System
Health.

## Quick start (macOS / Linux)

Requirements: Python 3.11+, Git, and optionally Ollama for local AI.

```bash
# 1. Create the virtual environment and install the project
scripts/setup_venv.sh

# 2. Initialise the SQLite database and source registry
.venv/bin/python -m osint_monitor.cli init

# 3. Collect and analyse public sources (first run can take several minutes)
.venv/bin/python -m osint_monitor.cli collect --no-ai

# 4. Generate a daily report (Markdown + HTML + PDF)
.venv/bin/python -m osint_monitor.cli report

# 5. Open the dashboard
.venv/bin/python -m osint_monitor.cli dashboard
# or: .venv/bin/streamlit run src/osint_monitor/dashboard/app.py
```

Local AI is enabled by default. To use it, start Ollama and make sure the configured model
is installed:

```bash
ollama pull qwen2.5-coder:3b
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

If the model is unavailable, collection and reporting still work; AI-dependent fields are
marked failed/skipped and are not replaced with invented text.

## CLI

```text
osint init                 Initialise database and source registry
osint collect              Run collection and analysis
osint report               Generate a daily or weekly report
osint dashboard            Launch the Streamlit dashboard
osint health               Probe source reachability
osint stats                Print database statistics
osint ai-check             Check the configured AI provider
osint verify               Environment sanity check
```

Useful options:

```bash
osint collect --no-ai --no-academic          # deterministic, news/government only
osint collect --web                          # add free web-search backends
osint collect --ai-max-articles 5            # bound local-model work
osint collect --ai-max-events 2              # bound event briefs
osint report --weekly                        # weekly assessment
osint dashboard --port 8501 --headless       # headless dashboard
```

## Daily automation

Install the per-user launchd agent (runs every day at 07:00 local time):

```bash
scripts/install_scheduler.sh
scripts/check_scheduler.sh
```

Run once immediately, inspect logs, or remove the agent:

```bash
launchctl kickstart -k gui/$(id -u)/com.osintmonitor.daily
tail -f logs/scheduler.log logs/launchd.err.log
scripts/remove_scheduler.sh
```

The agent uses absolute paths resolved from this checkout and the current user's `$HOME`.
No username is hard-coded. The daily script checks internet and Ollama availability,
falls back to `--no-ai` when the model is down, retries once on failure, and records the
outcome in `pipeline_runs` and the logs.

The Mac must be powered on and awake at 07:00 for the job to run at that exact time;
launchd otherwise runs it when the machine becomes available.

## Architecture

```text
config/sources.yaml ──► collectors ──► normalise/dedupe ──► SQLite (data/osint.db)
config/topics.yaml  ──► classifier ──► event clustering ──► confidence + implications
                                                     │
                                     optional Ollama ─┘
                                                     ▼
                                      Markdown / HTML / PDF reports
                                                     ▼
                                           Streamlit dashboard
```

See [ARCHITECTURE.md](ARCHITECTURE.md), [METHODOLOGY.md](METHODOLOGY.md) and
[DATA_SOURCES.md](DATA_SOURCES.md).

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ (verified on 3.15.2) |
| Configuration | Pydantic Settings, PyYAML, python-dotenv |
| HTTP | httpx, feedparser, BeautifulSoup/lxml, tenacity |
| Storage | SQLite in WAL mode |
| AI | Ollama (`qwen2.5-coder:3b` by default), Pydantic-validated JSON |
| Dashboard | Streamlit, pandas, Plotly |
| Reports | Markdown, custom HTML template, reportlab PDF |
| Automation | macOS launchd, Bash scripts |
| Quality | pytest, Ruff, mypy, pre-commit |

## Project layout

```text
config/                  source catalog and topic taxonomy
data/                    SQLite database and evidence (git-ignored)
docs/                    documentation, screenshots and example report
logs/                    structured runtime logs (git-ignored)
reports/                 archived briefs by date (git-ignored)
scripts/                 setup, verification and launchd scripts
src/osint_monitor/
  config/                Pydantic settings and topic loading
  collectors/            RSS/Atom, HTML, academic and health collectors
  database/              schema, models and repository
  intelligence/          classification, clustering, AI providers, reporting inputs
  reporting/             daily/weekly briefs and Markdown/HTML/PDF export
  research/              free search backends, extraction and research orchestration
  scheduler/             daily cycle and launchd entry point
  dashboard/             13-page Streamlit application
tests/                   unit and integration tests
```

## Configuration

Copy [`.env.example`](.env.example) to `.env` and adjust values. All settings use the
`OSINT_` prefix. Important settings:

| Variable | Default | Purpose |
|---|---|---|
| `OSINT_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `OSINT_OLLAMA_MODEL` | `qwen2.5-coder:3b` | Local model name |
| `OSINT_AI_ENABLED` | `true` | Enable optional AI enrichment |
| `OSINT_AI_MAX_ARTICLES_PER_RUN` | `20` | Bound article summaries per run |
| `OSINT_AI_MAX_EVENTS_PER_RUN` | `3` | Bound event briefs per run |
| `OSINT_CONTACT_EMAIL` | empty | Polite-pool contact for OpenAlex/Crossref |
| `OSINT_COLLECTOR_MAX_ITEMS_PER_SOURCE` | `40` | Items retained per source |
| `OSINT_DATA_DIR` | `data/` | Database location |
| `OSINT_REPORTS_DIR` | `reports/` | Report archive |
| `OSINT_LOG_LEVEL` | `INFO` | Logging level |

`.env`, the database, logs, reports, credentials and caches are excluded by
[`.gitignore`](.gitignore).

## Verification

```bash
.venv/bin/ruff check src tests app.py
.venv/bin/ruff format --check src tests app.py
.venv/bin/mypy src tests scripts
.venv/bin/python -m pytest -q
.venv/bin/python scripts/verify_env.py
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

The current suite covers configuration, logging, source models, database persistence,
collectors with mocked HTTP, search providers, SSRF/robots/prompt-injection defences,
classification, clustering, AI failure modes, reporting exports, the dashboard, scheduler
orchestration and the CLI. See [TESTING.md](TESTING.md) for results and manual checks.

## Example output

A complete generated brief is included at
[docs/examples/daily-2026-12-08.md](docs/examples/daily-2026-12-08.md). It was produced
from 404 public items collected during the preceding 24 hours and includes original source
links, confidence labels and explicit information gaps. The earlier
[docs/examples/daily-2026-12-07.md](docs/examples/daily-2026-12-07.md) is kept as a
historical example.

## Limitations and responsible use

- Source availability changes. A failed or empty feed is recorded as such; it is never
  filled with invented material.
- The default 3B local model is intentionally small. Its output is schema-validated and
  labelled, but it can still make mistakes; **verify claims against the cited sources**.
- Confidence describes the strength of the *reporting base*, not the truth of a claim.
- Respect source terms, robots rules and rate limits. The platform uses a polite user
  agent, per-host pacing, retries and bounded extraction.
- This is a research and monitoring tool, not an operational intelligence service.

## Roadmap

- Optional quantitative adapters for the catalogued SDMX/indicator endpoints.
- Better multilingual classification and translation-free entity extraction.
- Analyst feedback loop for cluster quality and source weighting.
- Saved search alerts and email/Signal delivery of the daily brief.
- Optional embeddings for semantic deduplication and cross-lingual clustering.
- Per-source compliance profiles and richer health history.

## Security

The platform treats all collected text as untrusted. It validates URLs, blocks private
and loopback targets (SSRF), honours `robots.txt` for article extraction, strips HTML,
escapes report titles, uses parameterised SQL, and wraps source text in explicit
untrusted-data delimiters for the model. See [ARCHITECTURE.md](ARCHITECTURE.md#security-boundaries)
and [FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md) for the audit summary.

## Documentation

- [INSTALLATION.md](INSTALLATION.md) — full setup and troubleshooting
- [USER_GUIDE.md](USER_GUIDE.md) — operating the CLI, dashboard and scheduler
- [ARCHITECTURE.md](ARCHITECTURE.md) — modules, data model and security boundaries
- [DATA_SOURCES.md](DATA_SOURCES.md) — source catalog and access methods
- [METHODOLOGY.md](METHODOLOGY.md) — collection, classification, confidence and AI use
- [TESTING.md](TESTING.md) — test strategy and verified results
- [CONTRIBUTING.md](CONTRIBUTING.md) — development workflow
- [FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md) — verified delivery report

## License

[MIT](LICENSE). Public-source content remains subject to the terms of the original
publishers.
