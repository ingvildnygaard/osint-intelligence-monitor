# Testing

This document records the test strategy, how to reproduce it, and the verified results
from the final QA pass on 2026-12-07/08.

## Test strategy

The suite is layered:

| Layer | What it proves |
|---|---|
| Unit | Parsing, dates, dedupe, validation, classification, clustering, confidence, AI error handling |
| Collector | RSS/Atom/HTML/academic normalisation with mocked HTTP; failure isolation |
| Database | Schema creation, inserts, dedupe, filters, events, analyses, stats, WAL |
| Research | Search providers, result normalisation, SSRF/robots defences, prompt-injection detection |
| Reporting | Section assembly, labels, Markdown/HTML/PDF export, archive paths |
| Dashboard | Data access, daily volume date handling, empty-state rendering |
| Scheduler/CLI | Daily orchestration, report generation, AI check, argument handling |

All network calls in tests are mocked. A live integration run is performed manually and
recorded below.

## How to run

```bash
# Everything
.venv/bin/python -m pytest -q

# With coverage
.venv/bin/python -m pytest -q --cov=osint_monitor --cov-report=term-missing

# A single file
.venv/bin/python -m pytest -q tests/test_intelligence.py

# Static checks
.venv/bin/ruff check src tests app.py
.venv/bin/ruff format --check src tests app.py
.venv/bin/mypy src tests scripts

# Environment and AI
.venv/bin/python scripts/verify_env.py
.venv/bin/python -m osint_monitor.cli ai-check --generate
```

## Final results

| Check | Command | Result |
|---|---|---|
| Unit/integration tests | `pytest -q` | **77 passed** in ~2.4 s |
| Coverage | `pytest --cov=osint_monitor` | **65%** statements, 1,382 missed of 4,573; core paths covered |
| Lint | `ruff check` | **All checks passed** |
| Formatting | `ruff format --check` | **92 files already formatted** |
| Types | `mypy src tests scripts` | **Success: no issues found in 93 source files** |
| Environment | `scripts/verify_env.py` | **15/15 passed** |
| Imports | import 7 core modules | all OK |
| Database | `PRAGMA integrity_check` | **ok**, WAL mode |
| AI service | `ai-check --generate` | available; validated `{status: ok, ready: true, model_family: Qwen}` |
| Real collection | `osint collect` | **959 items**, 151 events, 38 sources |
| Real report | `osint report` | Markdown, HTML and PDF generated |
| Dashboard | Streamlit + browser | 13 pages render; screenshots captured |
| Scheduler scripts | install/check/remove | install, status and removal verified |
| Shell syntax | `bash -n` on all scripts | clean |

## Test inventory (77 tests)

| File | Tests | Focus |
|---|---:|---|
| `test_intelligence.py` | 15 | Classification, entities, clustering, confidence, AI fallback |
| `test_research.py` | 11 | Search providers, extraction, SSRF, robots, injection |
| `test_database.py` | 10 | Schema, insert/dedupe, filters, events, analyses, stats |
| `test_utils.py` | 8 | Dates (including implausible future years), hashes, geography, SSRF |
| `test_scheduler_cli.py` | 7 | Scheduler orchestration, report, AI check, CLI help |
| `test_collectors.py` | 7 | RSS/Atom/HTML/academic collectors and failures |
| `test_sources.py` | 5 | Catalog validation and enabled selection |
| `test_reporting.py` | 4 | Daily sections, labels, exports |
| `test_config.py` | 4 | Settings and topic loading |
| `test_logging.py` | 3 | JSON/console logging and redaction |
| `test_dashboard.py` | 3 | Dashboard data, date axis, empty state |

## Regression tests added during final QA

| Defect | Regression |
|---|---|
| Crossref typo years (2116, 2117, 2121, 2200) distorted the 30-day chart | `test_utils.py` rejects dates more than seven days in the future; DB rows were normalised; chart shows real dates |
| `collect_all(sources=[])` fell back to all academic sources | Explicit empty selection now collects nothing |
| `ai-check --generate` returned an empty `{}` because free-form generation forced JSON mode | Uses a validated `HealthCheckOutput` schema and reports the model family |
| Dashboard metric labels overflowed/wrapped badly | Compact metric cards with responsive font sizing |
| `osint-dashboard` console script called a Streamlit page outside the runtime | New `dashboard/launcher.py` delegates to `streamlit run` |
| Bash 3.2 empty-array expansion broke the daily script | `${arr[@]+...}` form |
| `check_scheduler.sh` used a predictable temp file | `mktemp` with a trap |
| Scheduler did not pre-flight network/Ollama | Daily script checks both and falls back to `--no-ai` |

## Live integration evidence

### Collection

```json
{
  "articles_collected": 731,
  "articles_new": 161,
  "events_detected": 142,
  "sources_with_items": 38
}
```

- RSS/Atom/HTML and OpenAlex/Crossref/arXiv were exercised.
- Original URLs, publication dates, summaries, DOIs and source names were stored.
- Duplicates were suppressed by canonical URL and content hash.
- Source failures were isolated and recorded in `source_health`.

### AI

- Provider: Ollama, `http://127.0.0.1:11434`, model `qwen2.5-coder:3b`.
- Structured JSON inference validated against Pydantic schemas.
- Persisted: 2 article summaries, 5 event briefs, 25 confidence/implications analyses.
- Failure path: invalid output is recorded as `failed`; no fabricated text is stored.
- Unavailable path: collection/reporting continue with AI fields marked unavailable.

### Report

- 404 items, 60 events, 28 sources in the 24-hour window.
- Markdown, HTML and PDF exist at `reports/daily/2026-12-08/`.
- Original links, confidence labels, AI labels and information gaps are present.
- A sanitised copy is included at `docs/examples/daily-2026-12-08.md`; the 2026-12-07
example is retained for history.

### Dashboard

- Real Streamlit server at `http://127.0.0.1:8501`.
- Screenshots in `docs/screenshots/` for Overview, News Monitoring, Event Analysis,
  Daily Reports, System Health and Intelligence Search.
- Verified that the collection-volume axis uses real dates after the date fix.

### Scheduler

- `scripts/install_scheduler.sh` renders and loads `com.osintmonitor.daily`.
- `scripts/check_scheduler.sh` reports the plist, Python path, load state and last exit.
- `scripts/remove_scheduler.sh` unloads and removes the plist.
- Manual execution of `scripts/run_daily_pipeline.sh` completes and writes reports/logs.

## Security tests

The suite includes checks for:

- private/loopback URL rejection (SSRF);
- `robots.txt` enforcement for extraction;
- prompt-injection indicator detection;
- HTML stripping and control-character removal;
- untrusted-data delimiters around model input;
- SQL parameter binding;
- safe filenames for report exports;
- no shell execution or unsafe deserialisation in the runtime path.

A separate static scan checked for `shell=True`, `os.system`, `eval`, `verify=False`,
`pickle.loads`, unsafe `yaml.load`, hardcoded secrets and committed runtime artifacts.
See [FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md).

## Known gaps in test coverage

- Live third-party APIs are not part of the automated suite (they are flaky and
  rate-limited); they are exercised manually.
- PDF visual layout is checked by file validity and manual opening, not pixel comparison.
- Streamlit tests cover data/rendering helpers, not full browser automation in CI.
- DuckDuckGo search is experimental and may be unavailable; other providers are unaffected.
- The 65% coverage figure includes CLI/dashboard glue and defensive branches; core
  collection, intelligence and reporting paths are covered.

## Reproducing the live run

```bash
.venv/bin/python -m osint_monitor.cli init
.venv/bin/python -m osint_monitor.cli collect --no-ai
.venv/bin/python -m osint_monitor.cli collect --ai-max-articles 5 --ai-max-events 2
.venv/bin/python -m osint_monitor.cli report
.venv/bin/python -m osint_monitor.cli ai-check --generate
.venv/bin/python -m osint_monitor.cli dashboard
```
