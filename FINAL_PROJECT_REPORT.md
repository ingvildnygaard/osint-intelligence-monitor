# Final Project Report

**Project:** OSINT Intelligence Monitoring & Daily Reporting Platform
**Location:** `~/Documents/Standardprosjekt`
**Report date:** 2026-12-08
**Status:** Application complete, verified locally and published to the existing public
GitHub repository.

**Repository:** <https://github.com/ingvildnygaard/osint-intelligence-monitor>

## 1. Project overview

A local-first OSINT platform that collects public reporting and research, normalises and
deduplicates it, classifies and clusters developments, optionally enriches them with a
local model, and produces a source-cited daily intelligence brief in Markdown, HTML and
PDF. It includes a 13-page Streamlit dashboard and a macOS launchd job that runs daily at
07:00 local time.

No paid API key is required. The default model is local Ollama
(`qwen2.5-coder:3b`). If inference is unavailable, AI fields are marked
failed/skipped/unavailable; the platform never substitutes fabricated text.

## 2. Features delivered

- Curated catalog of 59 public sources (55 enabled) covering governments, central banks,
  EU/NATO/UN bodies, think tanks, scholarly APIs, specialist media and reference data.
- RSS/Atom, HTML listing and OpenAlex/Crossref/arXiv collection with retries, timeouts,
  per-host pacing and failure isolation.
- Canonical-URL and content-hash deduplication; implausible-date rejection.
- 12-topic rule-based classification, entity extraction and geographic inference.
- Event detection and clustering with significance and confidence labels.
- Optional local AI: article summaries, event briefs, confidence and implications,
  schema-validated and bounded.
- 15-section daily and 7-day weekly briefs with original source links, confidence labels,
  AI labelling and explicit information gaps.
- Markdown, HTML and PDF export archived by date; report metadata in SQLite.
- 13-page Streamlit dashboard for monitoring, events, trends, reports, search, data
  exploration and system health.
- CLI: `init`, `collect`, `report`, `dashboard`, `health`, `stats`, `ai-check`, `verify`.
- macOS launchd daily automation with install/check/remove scripts, pre-flight checks,
  one retry and logs.
- Security controls for SSRF, robots rules, HTML sanitisation, prompt injection,
  parameterised SQL, secret handling and untrusted model input.
- Full documentation, real screenshots and a real example report.

## 3. Architecture

```text
config/sources.yaml + config/topics.yaml
        │
        ▼
collectors (RSS/Atom/HTML/OpenAlex/Crossref/arXiv)
        │
        ▼
normalise + dedupe + date validation + classify
        │
        ▼
SQLite (WAL) ──► event clustering ──► optional Ollama enrichment
        │                                   │
        ▼                                   ▼
15-section reports (MD/HTML/PDF)      Streamlit dashboard
        │
        ▼
reports/<kind>/<date>/ + reports table
```

Detailed module boundaries, data model and security boundaries are in
[ARCHITECTURE.md](ARCHITECTURE.md). Methodology and confidence formulas are in
[METHODOLOGY.md](METHODOLOGY.md).

## 4. Research integrations

| Integration | Status | Notes |
|---|---|---|
| RSS / Atom | Verified | 29 RSS + 3 Atom entries in the catalog |
| HTML listings | Verified | Council, EEAS, NATO, Carnegie, ISW, OECD newsroom |
| OpenAlex | Verified | Topic queries, abstracts, DOI, polite-pool mailto |
| Crossref | Verified | Metadata, DOI, publication dates; typo-year dates rejected |
| arXiv | Verified | Atom API, abstracts, DOI where available |
| Europe PMC / DOAJ / OpenAIRE / Semantic Scholar | Catalogued / optional | Access details recorded; not all are in the default article path |
| GDELT | Verified backend | Search provider; rate-limit aware |
| Wikipedia / DuckDuckGo / local corpus | Available | DuckDuckGo is experimental |
| IMF / World Bank / OECD / Eurostat / BIS / UN Comtrade / UNHCR | Catalogued | Reference-data endpoints, not converted to news |

38 sources yielded items in the verified run. Source access rules, disabled sources and
re-verification steps are in [DATA_SOURCES.md](DATA_SOURCES.md).

## 5. AI configuration

| Item | Value |
|---|---|
| Provider | Ollama (local) |
| Endpoint | `http://127.0.0.1:11434` |
| Model | `qwen2.5-coder:3b` (~1.9 GB, Q4) |
| Hardware | Apple M2, 8 GB, 100% GPU via Metal |
| Structured output | JSON-schema constrained decoding + Pydantic validation |
| Limits | 20 article summaries, 3 event briefs per run; `num_ctx=4096`; `num_predict<=900` |
| Failure behaviour | `failed`/`skipped` status; no fabricated replacement |
| Paid key | Not required; optional OpenAI-compatible endpoint only |

Verified: service reachable, model installed, structured JSON returned, article summaries,
event briefs, confidence and implication analyses persisted.

## 6. Dashboard

Start:

```bash
.venv/bin/python -m osint_monitor.cli dashboard
```

Open <http://127.0.0.1:8501>.

Pages: Overview, News Monitoring, Academic Research, Political Intelligence, Economic
Intelligence, Security Monitoring, Geopolitical Monitoring, Event Analysis, Trend
Analysis, Daily Reports, Intelligence Search, Data Explorer, System Health.

Screenshots (captured from the running app) are in `docs/screenshots/`:

- `01-overview.png`
- `02-news-monitoring.png`
- `03-event-analysis.png`
- `04-daily-reports.png`
- `05-system-health.png`
- `06-intelligence-search.png`

## 7. Daily reporting

```bash
.venv/bin/python -m osint_monitor.cli report
.venv/bin/python -m osint_monitor.cli report --weekly
```

The report is built from stored evidence only. It includes:

- reporting period, generation time and evidence base;
- executive summary and ranked developments;
- political, economic, security and geopolitical assessments;
- academic research, regional assessments, trends and risks;
- implications, outlook, alternative scenarios and information gaps;
- a complete source list with original URLs;
- an explicit methodology note and AI labels.

Verified report: 404 items, 60 events, 28 sources in the 24-hour window, exported to
`reports/daily/2026-12-08/daily-2026-12-08.{md,html,pdf}`. A copy is included at
`docs/examples/daily-2026-12-08.md`; the earlier 2026-12-07 example is retained.

## 8. Scheduler configuration

| Item | Value |
|---|---|
| Label | `com.osintmonitor.daily` |
| Plist | `~/Library/LaunchAgents/com.osintmonitor.daily.plist` |
| Domain | `gui/$UID` |
| Schedule | Daily at 07:00 local time |
| Entry point | `/bin/bash <repo>/scripts/run_daily_pipeline.sh` |
| Working directory | Repository root (resolved from the script) |
| Logs | `logs/launchd.out.log`, `logs/launchd.err.log`, `logs/scheduler.log` |
| Pre-flight | Internet check, Ollama check; falls back to `--no-ai` |
| Retry | One retry after 60 s by default (`OSINT_MAX_ATTEMPTS`) |

Management:

```bash
scripts/install_scheduler.sh
scripts/check_scheduler.sh
launchctl kickstart -k gui/$(id -u)/com.osintmonitor.daily
scripts/remove_scheduler.sh
```

The Mac must be powered on and available for local execution. If it is asleep at 07:00,
launchd runs the job when the machine wakes, subject to macOS power policy.

## 9. Test results

| Check | Result |
|---|---|
| `pytest -q` | **77 passed** |
| Coverage | **65%** statements (core paths covered) |
| `ruff check src tests app.py` | **All checks passed** |
| `ruff format --check` | **clean** |
| `mypy src tests scripts` | **no issues in 93 files** |
| `scripts/verify_env.py` | **15/15 passed** |
| Import checks | 7 core modules import cleanly |
| Database integrity | **ok**, WAL mode |
| AI inference | **available**, validated structured output |
| Real collection | **959 items**, **151 events**, **38 sources** |
| Report generation | Markdown, HTML, PDF generated |
| Dashboard startup | Streamlit healthy; 13 pages render |
| Scheduler install/check/remove | Verified |
| Shell syntax | `bash -n` clean |

Detailed test inventory and regression tests are in [TESTING.md](TESTING.md).

## 10. Defects found and fixed during final QA

| Defect | Fix |
|---|---|
| Crossref typo years (2116, 2117, 2121, 2200) distorted the 30-day chart | Reject dates > 7 days in the future, normalise existing rows, add regression test |
| `collect_all(sources=[])` fell back to all academic sources | Explicit empty selection now collects nothing |
| `ai-check --generate` returned an empty `{}` because free-form generation forced JSON mode | Use a validated `HealthCheckOutput` schema |
| Dashboard metric labels overflowed | Compact HTML metric cards with responsive font sizing |
| `osint-dashboard` console script called a Streamlit page outside the runtime | New `dashboard/launcher.py` delegates to `streamlit run` |
| Bash 3.2 empty-array expansion broke the daily script | `${arr[@]+...}` form |
| Scheduler check used a predictable temp file | `mktemp` + `trap` cleanup |
| Daily script had no network/Ollama pre-flight or retry | Added both, with `--no-ai` fallback and one retry |
| Report date axis could show future years | Fixed at parse time and corrected existing rows |

## 11. Security audit

Checked for and found **no**:

- hardcoded credentials, API keys, passwords or tokens in tracked files;
- `.env`, database, logs, reports, model files or caches staged for publication;
- `shell=True`, `os.system`, `eval`, `exec`, `pickle.loads`, `verify=False` or unsafe
  `yaml.load` in the runtime path;
- unparameterised SQL injection paths (dynamic fragments are static internal columns);
- unescaped report titles or unsafe filenames;
- private/loopback URL fetching (SSRF defence);
- robots.txt bypass in article extraction;
- direct execution of collected page content.

Mitigations:

- collected text is stripped and wrapped in untrusted-data delimiters;
- prompt-injection indicators are detected and flagged;
- AI output is schema-validated and labelled;
- secrets come only from environment/`.env` and are never logged;
- `.gitignore` excludes `.venv`, `.env`, databases, logs, reports, keys, caches and model
  weights.

## 12. Publication status

**Status:** Published and verified.

- **Repository:** <https://github.com/ingvildnygaard/osint-intelligence-monitor>
- **Default branch:** `main`
- **Remote HEAD:** `7bae29f` at the time of this report (plus the documentation update
  that records this URL)
- **Existing history preserved:** the original `17047ac Initial commit` is the first
  commit; the delivery was added on top, not force-pushed.
- **Authentication:** GitHub CLI 2.106.1, browser/device flow, account `ingvildnygaard`.
- **Git identity:** `ingvildnygaard <362293015+ingvildnygaard@users.noreply.github.com>`.

Delivery commits:

| Commit | Message |
|---|---|
| `5f9ba21` | Implement OSINT collection, analysis and reporting platform |
| `b4f6cc1` | Add architecture, methodology and operating documentation |
| `7bae29f` | Add verified test results, screenshots and delivery report |

Verification performed:

```bash
git ls-remote origin main          # matched local HEAD
gh api repos/.../commits           # history visible
gh api repos/.../git/trees/main    # 147 tracked paths, no runtime data
gh api repos/.../readme            # README present (11,873 bytes)
```

The remote tree contains no `.env`, database, logs, reports, virtual environment, caches,
keys or model files. `logs/.gitkeep` and `reports/.gitkeep` are intentional empty
placeholders so the runtime directories can exist after clone.

**Verified URL:** <https://github.com/ingvildnygaard/osint-intelligence-monitor>

## 13. Exact operating commands

```bash
cd ~/Documents/Standardprosjekt

# One-time setup
scripts/setup_venv.sh
cp .env.example .env
.venv/bin/python -m osint_monitor.cli init

# Daily operation
.venv/bin/python -m osint_monitor.cli collect
.venv/bin/python -m osint_monitor.cli report
.venv/bin/python -m osint_monitor.cli dashboard

# Deterministic / bounded runs
.venv/bin/python -m osint_monitor.cli collect --no-ai
.venv/bin/python -m osint_monitor.cli collect --ai-max-articles 5 --ai-max-events 2
.venv/bin/python -m osint_monitor.cli report --weekly

# Health and verification
.venv/bin/python -m osint_monitor.cli health
.venv/bin/python -m osint_monitor.cli stats
.venv/bin/python -m osint_monitor.cli ai-check --generate
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests app.py
.venv/bin/mypy src tests scripts

# Scheduler
scripts/install_scheduler.sh
scripts/check_scheduler.sh
launchctl kickstart -k gui/$(id -u)/com.osintmonitor.daily
scripts/remove_scheduler.sh
```

## 14. Known limitations

- Reference-data endpoints (IMF, World Bank, OECD, Eurostat, BIS, UN Comtrade, UNHCR) are
  catalogued but not converted into article records.
- Rule-based classification and clustering can miss nuance, split a development or merge
  similar stories. Confidence is a reporting-strength heuristic, not truth.
- The 3B local model can be wrong or generic; output is labelled and must be checked
  against sources.
- Coverage depends on public feeds; blocked or changed sources are recorded as failures.
- Primarily English-language quality; non-English collection is supported but weaker.
- Live third-party APIs are tested manually, not in the automated suite.
- The scheduler requires the Mac to be powered on; it is not a cloud service.

## 15. Future improvements

- Quantitative adapters for SDMX/indicator sources.
- Multilingual classification and semantic/embedding deduplication.
- Analyst feedback on clusters and source weighting.
- Saved searches and delivery of the brief by email/Signal.
- Per-source compliance profiles and richer health history.
- Optional vector search over stored evidence.

## 16. Handover checklist

- [x] Application implemented and importable
- [x] Real public collection verified
- [x] Academic retrieval verified
- [x] Local AI inference verified
- [x] Analysis, clustering and confidence verified
- [x] Source attribution and original links verified
- [x] Daily reports generated and archived
- [x] Historical report layout and metadata verified
- [x] Dashboard launches and renders
- [x] Screenshots captured from the running app
- [x] launchd automation implemented and tested
- [x] Automated tests, lint, types and environment checks pass
- [x] Security audit complete
- [x] Documentation complete
- [x] Example report included
- [x] Existing GitHub repository identified and authenticated
- [x] Verified push and public URL

All items are complete. The repository is public and the pushed tree was verified against
the local HEAD.
