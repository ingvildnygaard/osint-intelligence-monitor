# Installation

This guide installs the platform on macOS or Linux with Python 3.11+. The verified
environment is macOS 14.6.1 on an Apple M2 with 8 GB RAM and Python 3.15.2.

## Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | 3.12 or 3.13 recommended; 3.15 is verified with the workaround below |
| Git | To clone and version the project |
| ~2 GB free disk | Virtual environment plus database and reports |
| Ollama (optional) | Local AI; not required for collection or reports |
| `chflags` (macOS) | Used by the setup script to clear hidden-file flags |

No paid API key is needed. `OSINT_CONTACT_EMAIL` is recommended for polite-pool access to
OpenAlex and Crossref.

## 1. Get the project

```bash
git clone <repository-url> Standardprosjekt
cd Standardprosjekt
```

If the project is already on disk, work from its root. The repository must not contain
`.env`, `data/osint.db`, reports, logs or credentials; those are created locally.

## 2. Create the environment

The recommended path:

```bash
scripts/setup_venv.sh
```

This creates `.venv`, upgrades packaging tools, installs the project in editable mode with
development dependencies, clears macOS hidden flags, installs a small `sitecustomize.py`
safety net, and runs `pip check`.

Manual equivalent:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e ".[dev]"
```

Verify imports:

```bash
.venv/bin/python -c "import osint_monitor; print(osint_monitor.__version__)"
```

### macOS + Python 3.15 note

Python 3.15 on macOS skips `*.pth` files carrying the `UF_HIDDEN` flag. Some tools set that
flag on files under dot-directories, which silently breaks the editable install.
`scripts/setup_venv.sh` runs `chflags -R nohidden .venv` and writes a `sitecustomize.py`
that adds `src/` to `sys.path` if needed. This is reproducible and harmless on other
versions.

## 3. Configure

```bash
cp .env.example .env
```

Edit `.env` as needed. Settings use the `OSINT_` prefix; environment variables win over
`.env`.

| Variable | Default | Purpose |
|---|---|---|
| `OSINT_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `OSINT_OLLAMA_MODEL` | `qwen2.5-coder:3b` | Model name |
| `OSINT_AI_ENABLED` | `true` | Enable optional AI enrichment |
| `OSINT_AI_MAX_ARTICLES_PER_RUN` | `20` | Bound article summaries |
| `OSINT_AI_MAX_EVENTS_PER_RUN` | `3` | Bound event briefs |
| `OSINT_CONTACT_EMAIL` | empty | Polite-pool contact address |
| `OSINT_HTTP_TIMEOUT_SECONDS` | `30` | Per-request timeout |
| `OSINT_COLLECTOR_MAX_ITEMS_PER_SOURCE` | `40` | Items retained per source |
| `OSINT_DATA_DIR` | `data/` | SQLite location |
| `OSINT_REPORTS_DIR` | `reports/` | Report archive |
| `OSINT_LOG_LEVEL` | `INFO` | Logging level |

`OSINT_CLOUD_AI_BASE_URL`, `OSINT_CLOUD_AI_API_KEY` and `OSINT_CLOUD_AI_MODEL` are
optional. If they are absent, the platform stays fully local.

## 4. Initialise the database

```bash
.venv/bin/python -m osint_monitor.cli init
```

This creates `data/osint.db` in WAL mode, applies the schema and syncs the 59-entry source
catalog. It is idempotent.

Check the environment:

```bash
.venv/bin/python scripts/verify_env.py
```

Expected: 15 checks pass, including imports, settings, logging, source catalog, Ollama
reachability, model presence and structured JSON inference.

## 5. Local AI (optional)

Install Ollama from <https://ollama.com/> and pull a small model:

```bash
ollama pull qwen2.5-coder:3b
ollama list
```

Check the integration:

```bash
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

A healthy response includes the provider, model, `available: true`, a validated sample
(`status: ok`, `ready: true`) and a latency figure. If Ollama is not running, the command
returns non-zero and the platform continues without AI. It never fabricates output.

On an 8 GB machine, avoid models above roughly 4B parameters. The default 3B model is
about 1.9 GB and runs on the GPU via Metal.

## 6. First collection and report

```bash
# Deterministic first run (no model)
.venv/bin/python -m osint_monitor.cli collect --no-ai

# Generate Markdown, HTML and PDF
.venv/bin/python -m osint_monitor.cli report
```

The first run can take several minutes because it polls dozens of sources. Outputs:

```text
data/osint.db
reports/daily/YYYY-MM-DD/daily-YYYY-MM-DD.md
reports/daily/YYYY-MM-DD/daily-YYYY-MM-DD.html
reports/daily/YYYY-MM-DD/daily-YYYY-MM-DD.pdf
```

Add AI enrichment with explicit bounds:

```bash
.venv/bin/python -m osint_monitor.cli collect --ai-max-articles 5 --ai-max-events 2
```

## 7. Dashboard

```bash
.venv/bin/python -m osint_monitor.cli dashboard
# or
.venv/bin/streamlit run src/osint_monitor/dashboard/app.py
```

Open <http://127.0.0.1:8501>. Use `--port` and `--headless` for other setups:

```bash
.venv/bin/python -m osint_monitor.cli dashboard --port 8502 --headless
```

The dashboard is read-only. It reads the same SQLite database as the CLI.

## 8. Daily automation (macOS)

```bash
scripts/install_scheduler.sh
scripts/check_scheduler.sh
```

The agent is labelled `com.osintmonitor.daily`, written to
`~/Library/LaunchAgents/com.osintmonitor.daily.plist`, and loaded into `gui/$UID`. It runs
`scripts/run_daily_pipeline.sh` at **07:00 local time** every day. `RunAtLoad` is false.

Run once immediately to test:

```bash
launchctl kickstart -k gui/$(id -u)/com.osintmonitor.daily
tail -f logs/launchd.out.log logs/launchd.err.log logs/scheduler.log
```

Remove it cleanly:

```bash
scripts/remove_scheduler.sh
```

The scripts resolve the checkout and Python interpreter from their own location. No
username or absolute checkout path is hard-coded. If macOS asks for Full Disk Access,
grant it to `bash`/the terminal only if you intentionally store the project in a protected
location; the default `~/Documents` checkout normally works.

## 9. Verification

```bash
.venv/bin/ruff check src tests app.py
.venv/bin/ruff format --check src tests app.py
.venv/bin/mypy src tests scripts
.venv/bin/python -m pytest -q
.venv/bin/python scripts/verify_env.py
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `No module named osint_monitor` | Re-run `scripts/setup_venv.sh`; on Python 3.15 check the hidden-file workaround |
| `ai-check` returns 1 | Ollama is not running or the model is missing: `ollama serve`, `ollama pull qwen2.5-coder:3b` |
| Collection returns many source errors | Network, rate limits or changed feeds; run `osint health`, inspect `logs/`, update `config/sources.yaml` |
| Dashboard shows no data | Run `osint init` and `osint collect`; confirm `OSINT_DATA_DIR` and the current working directory |
| Dates look wrong | Re-run collection; implausible future dates are rejected. Check `published_at` in the DB |
| PDF has missing glyphs | A Unicode system font is preferred; install Arial Unicode or use the HTML report |
| launchd job not running | `scripts/check_scheduler.sh`, inspect `logs/launchd.err.log`, confirm the plist is loaded in `gui/$UID` |
| `launchctl bootstrap` fails | A previous agent may still be loaded: `scripts/remove_scheduler.sh`, then reinstall |
| `pip install` fails on lxml/reportlab | Install Xcode Command Line Tools (`xcode-select --install`) and retry |

## Uninstall

```bash
scripts/remove_scheduler.sh
rm -rf .venv data reports logs
```

Remove `.env` separately if it contains local settings. The source tree can then be
deleted. No system-wide changes are made by the project; Ollama is managed by its own
installer.

## Next steps

- [USER_GUIDE.md](USER_GUIDE.md) for day-to-day operation
- [DATA_SOURCES.md](DATA_SOURCES.md) to add or re-verify sources
- [METHODOLOGY.md](METHODOLOGY.md) to understand scoring and AI use
- [TESTING.md](TESTING.md) for the verification matrix
