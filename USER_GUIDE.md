# User Guide

This guide covers day-to-day operation: running collection, reading the dashboard,
generating and interpreting reports, scheduling the daily cycle, and troubleshooting.

## The mental model

```text
collect  →  normalise + dedupe  →  classify + cluster  →  optional AI  →  report / dashboard
```

- **Collected items** are the evidence.
- **Events** are clusters of items about the same development.
- **Confidence** describes the strength of the reporting base, not the truth of a claim.
- **AI text** is optional, labelled and never a substitute for reading sources.

## CLI overview

```bash
.venv/bin/osint --help
```

Commands:

| Command | Purpose |
|---|---|
| `init` | Create/upgrade the database and sync the source catalog |
| `collect` | Collect, classify, cluster and optionally enrich with AI |
| `report` | Generate a daily or weekly Markdown/HTML/PDF brief |
| `dashboard` | Launch the Streamlit app |
| `health` | Probe source reachability and record latency/status |
| `stats` | Print database statistics as JSON |
| `ai-check` | Check the AI provider; `--generate` runs a validated inference |
| `verify` | Print environment configuration |

If the `osint` script is not on your `PATH`, use
`.venv/bin/python -m osint_monitor.cli <command>`.

## Daily workflow

### 1. Collect

```bash
# Normal daily run (AI enabled, uses local Ollama if available)
.venv/bin/python -m osint_monitor.cli collect

# Fast deterministic run
.venv/bin/python -m osint_monitor.cli collect --no-ai

# Add live web search (more noise, more coverage)
.venv/bin/python -m osint_monitor.cli collect --web

# News/government only, no academic APIs
.venv/bin/python -m osint_monitor.cli collect --no-academic

# Bound local-model work on a small machine
.venv/bin/python -m osint_monitor.cli collect --ai-max-articles 5 --ai-max-events 2
```

Collection prints a JSON summary including inserted items, events and AI counts. Every
run is recorded in `pipeline_runs`; source outcomes are recorded in `source_health`.

### 2. Generate a report

```bash
.venv/bin/python -m osint_monitor.cli report
.venv/bin/python -m osint_monitor.cli report --weekly
.venv/bin/python -m osint_monitor.cli report --hours 48
```

Outputs are archived by date:

```text
reports/daily/2026-12-07/daily-2026-12-07.md
reports/daily/2026-12-07/daily-2026-12-07.html
reports/daily/2026-12-07/daily-2026-12-07.pdf
```

Open the HTML in a browser for the best reading experience. The Markdown is the canonical
source; the PDF is a portable rendering.

### 3. Review

```bash
.venv/bin/python -m osint_monitor.cli stats
.venv/bin/python -m osint_monitor.cli health
```

Then open the dashboard and check:

1. **Overview** — volume, topics, recent high-relevance items.
2. **Event Analysis** — whether the top developments make sense and have multiple sources.
3. **Daily Reports** — the generated brief and download links.
4. **System Health** — failed sources and AI status.

## Reading a report

The brief contains 15 sections. Start with:

- **Executive Summary** — evidence base, leading themes, top developments.
- **Key Intelligence Developments** — one block per event with source count, confidence and
  links. Read the linked originals before acting.
- **Information Gaps** — what the collected material does not establish.
- **Sources and References** — the complete link list.

Labels you will see:

| Label | Meaning |
|---|---|
| `high` / `medium` / `low` confidence | Strength of the reporting base (source count, diversity, official share, recency) |
| "AI-generated analysis validated against a structured schema" | Text produced by the local model and validated; check the sources |
| "Deterministic" | Counts, categories and rules; no model involved |
| "Insufficient information" | No evidence in the window; the report does not invent any |

A high-confidence event can still be factually wrong if the underlying reporting is wrong.
Confidence is not truth.

## Dashboard

Start it with:

```bash
.venv/bin/python -m osint_monitor.cli dashboard
```

or:

```bash
.venv/bin/python -m streamlit run src/osint_monitor/dashboard/app.py
```

Default URL: <http://127.0.0.1:8501>.

Pages:

| Page | Use it for |
|---|---|
| **Overview** | Totals, 30-day volume, topic mix, leading developments, recent high-relevance items |
| **News Monitoring** | Media reporting with date, topic, source and country filters |
| **Academic Research** | OpenAlex/Crossref/arXiv items, DOIs and open-access links |
| **Political Intelligence** | Political development and political-economy items |
| **Economic Intelligence** | Economic, trade, energy and central-bank material |
| **Security Monitoring** | Defence, conflict and cybersecurity items |
| **Geopolitical Monitoring** | Geopolitics and international relations |
| **Event Analysis** | Ranked events, evidence, confidence, source lists |
| **Trend Analysis** | Topic and entity trends over time |
| **Daily Reports** | Browse archived reports and open Markdown/HTML/PDF |
| **Intelligence Search** | Search the local corpus; optionally query external free backends |
| **Data Explorer** | Inspect stored articles and source health |
| **System Health** | AI availability, source status, pipeline runs, database counts |

The sidebar shows the item/event count and whether AI is online. The dashboard is
read-only; use the CLI to collect or report.

### Search notes

- **Local corpus** is fast and offline; it searches stored titles, summaries and content.
- **External backends** (GDELT, OpenAlex, Crossref, arXiv, DuckDuckGo, Wikipedia) require
  network access and may be rate-limited.
- DuckDuckGo is experimental. If it is blocked, the other backends still work.
- Search results are untrusted text. The platform sanitises and stores them; it does not
  execute page content.

## Scheduling

Install the daily 07:00 local job:

```bash
scripts/install_scheduler.sh
scripts/check_scheduler.sh
```

Useful commands:

```bash
# Run the job immediately
launchctl kickstart -k gui/$(id -u)/com.osintmonitor.daily

# Inspect logs
tail -n 100 logs/scheduler.log
tail -n 100 logs/launchd.err.log

# Remove the job
scripts/remove_scheduler.sh
```

The job runs `scripts/run_daily_pipeline.sh`, which resolves the checkout from its own
location and executes the scheduler. Manual runs accept pass-through options:

```bash
scripts/run_daily_pipeline.sh --no-ai
scripts/run_daily_pipeline.sh --web
OSINT_AI=0 scripts/run_daily_pipeline.sh
```

If the laptop is asleep at 07:00, launchd runs the job when it wakes (subject to macOS
power policy). Use `pmset` or leave the machine powered if exact timing matters.

## Statistics and health

```bash
.venv/bin/python -m osint_monitor.cli stats --days 7
.venv/bin/python -m osint_monitor.cli health --all
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

`stats` returns JSON with totals, category/topic/source breakdowns and AI status. `health`
probes sources and writes results. `ai-check --generate` runs a small schema-validated
inference; it returns non-zero if the model is unavailable.

## Tuning

| Goal | Change |
|---|---|
| More items per run | Raise `OSINT_COLLECTOR_MAX_ITEMS_PER_SOURCE` |
| Faster runs | Lower it; use `--no-ai`; use `--no-academic` |
| Less AI load | Lower `OSINT_AI_MAX_ARTICLES_PER_RUN` and `OSINT_AI_MAX_EVENTS_PER_RUN` |
| Different model | Set `OSINT_OLLAMA_MODEL` (keep it ≤ ~4B on 8 GB) |
| Polite-pool contact | Set `OSINT_CONTACT_EMAIL` |
| Different database/report location | Set `OSINT_DATA_DIR` / `OSINT_REPORTS_DIR` |

## Troubleshooting

| Problem | What to check |
|---|---|
| No new items | Run `health`; feeds may be rate-limited or changed |
| Many source failures | Check `logs/osint.log` / `logs/cli.log`; update `config/sources.yaml` |
| AI unavailable | `ollama serve`; `ollama list`; `ai-check` |
| AI output missing | Check `analyses.status`; failed validation is recorded, not hidden |
| Dashboard empty | Run `init` and `collect`; confirm the database path |
| Report empty | Widen `--hours` or collect first; insufficient evidence is stated explicitly |
| Scheduler not firing | `scripts/check_scheduler.sh`; inspect launchd logs; reinstall |
| Duplicate items | Canonical URL/hash dedupe should prevent them; inspect `canonical_url` |
| Future dates | Implausible dates are rejected at parse time; re-collect |

## Responsible use

- Verify claims against the linked originals.
- Respect publisher terms and robots rules.
- Do not present model output as verified fact.
- Treat confidence as a property of the reporting base.
- Keep `.env`, the database and reports private; they are git-ignored by default.
