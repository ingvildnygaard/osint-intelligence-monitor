# Environment Setup

Verification date: **2026-12-06**. Everything below was executed and checked on this
machine; no steps are aspirational. This document records the verified development environment from the setup phase. The
application is now implemented and verified; see `FINAL_PROJECT_REPORT.md` and
`DEVELOPMENT_PROGRESS.md` for the delivery status.

## Hardware

| Item | Value |
|---|---|
| Machine | MacBook Air (Mac14,2) |
| macOS | 14.6.1 (23G93) |
| CPU | Apple M2, 8 cores, arm64 |
| GPU | Apple M2, 8-core GPU, Metal 3 |
| RAM | 8 GB unified memory |
| Disk | 228 GiB total, ~10 GiB free after setup |
| Display | 2560 × 1664 Retina |
| Command Line Tools | `/Library/Developer/CommandLineTools` |

8 GB RAM drove the model choice: one ~2 GB Q4 model that fits in Metal memory with
headroom, instead of a 7B+ model that would swap.

## Software versions

| Software | Version | Location / notes |
|---|---|---|
| Python | 3.15.2 | `/Library/Frameworks/Python.framework/Versions/3.15` |
| pip | 26.3 | inside `.venv` (`require-virtualenv = true`) |
| Git | 2.56.1 | `~/homebrew/bin/git` (Homebrew); Apple 2.39.5 untouched |
| Homebrew | 7.0.19 | user-local `~/homebrew`, no sudo |
| VS Code | 1.149.0 (arm64) | `/Applications/Visual Studio Code.app` |
| OpenCode | 2.4.5 | desktop app + CLI at `~/homebrew/bin/opencode` |
| Ollama | 0.40.21 | `~/Applications/Ollama.app`, CLI symlinked into `~/homebrew/bin` |
| Git identity | **not configured** | blocker for committing (see below) |
| GitHub CLI | not installed | not required |

## Python environment

- Virtualenv: `.venv/` created with Python 3.15.2; project installed editable.
- Runtime dependencies: `httpx 0.29.0`, `feedparser 6.0.14`, `pydantic 2.14.4`,
  `pydantic-settings 2.16.4`, `structlog 26.1.0`, `python-dotenv 1.2.4`,
  `PyYAML 6.0.4`, `tenacity 9.2.1`.
- Dev tooling: `ruff 0.17.6`, `pytest 9.2.0`, `pytest-cov 7.1.0`, `mypy 2.4.1`,
  `pre-commit 4.7.0`, `types-PyYAML`.
- Exact resolved versions: [`requirements.lock`](requirements.lock) (43 pins).
- `pip check`: **no broken requirements**.
- Rebuild reproducibly: `./scripts/setup_venv.sh`.

### Structured logging

`src/osint_monitor/logging_config.py` configures structlog + stdlib logging with a shared
JSON processor chain. Both application logs and third-party `logging` records become
line-delimited JSON with `timestamp`, `level`, `logger`, `event` and bound key/values.
A file handler can be enabled via `configure_logging(log_file=...)`; tests verify stdout
and file output.

### VS Code

`.vscode/settings.json` pins the interpreter to `${workspaceFolder}/.venv/bin/python`,
enables Pytest discovery, strict Pylance analysis, Ruff formatting/organising on save,
and adds `src/` to the analysis path. Installed and verified extensions:

| Extension | Version |
|---|---|
| `ms-python.python` | 2026.10.0 |
| `ms-python.vscode-pylance` | 2026.4.1 |
| `charliermarsh.ruff` | 2026.98.0 |
| `ms-python.mypy-type-checker` | 2026.8.0 |
| `ms-python.debugpy` | (dependency of Python extension) |
| `ms-python.vscode-python-envs` | (dependency) |

## Ollama and local AI

- Installed from the official `Ollama-darwin.zip` into `~/Applications/Ollama.app`
  (no administrator rights required); CLI: `~/homebrew/bin/ollama`.
- Managed by LaunchAgent `~/Library/LaunchAgents/com.ollama.serve.plist`
  (`com.ollama.serve`), bound to `127.0.0.1:11434`, starts at login, `KeepAlive`.
- Selected model: **`qwen2.5-coder:3b`** — 1.9 GB, Q4, 3B parameters.
  - Fits the 8 GB machine with Metal offload; `ollama ps` reports **100% GPU**,
    2.2 GB resident, context 4096.
  - Chosen for code assistance, summarisation, analytical reasoning and structured
    JSON; strong instruction/JSON adherence at low memory.
  - Larger 7B/8B models were rejected deliberately: they would exceed comfortable
    unified-memory headroom on an 8 GB M2 and slow the whole machine.
- Verified: `/api/version`, `/api/tags`, and `/api/generate` with `format=json`.
  Result: `{"status": "ok", "model": "Qwen", "score": 10}`.
- Logs: `~/Library/Logs/ollama-serve.log`.
- Restart: `launchctl kickstart -k gui/$(id -u)/com.ollama.serve`.

## OpenCode

- Desktop app 2.4.5 unchanged; CLI exposed as `opencode` via
  `~/homebrew/bin/opencode` → app bundle CLI.
- Config added without touching existing credentials/service config:
  `~/.config/opencode/opencode.json` registers the built-in `ollama` provider at
  `http://127.0.0.1:11434/v1`.
- Model discovery verified: `opencode models` lists `ollama/qwen2.5-coder:3b`.
- End-to-end inference verified:
  `opencode run -m ollama/qwen2.5-coder:3b "Reply with exactly the word OK"` → `OK`.
- **Separation of concerns:** OpenCode's default coding model was not changed (still the
  existing hosted model, e.g. `opencode/deepseek-v4.1-flash-free`); the local Ollama model
  is an optional addition. The OSINT application reads its own model from
  `OSINT_OLLAMA_MODEL` independently.

## Project structure and configuration

```
.venv/            Python 3.15 virtualenv (pip restricted to virtualenvs)
src/osint_monitor settings, structured logging, source catalog loader, CLI
tests/            12 tests
config/           sources.yaml (59 research sources)
data/raw|processed/  evidence storage (git-ignored)
reports/          generated briefings (git-ignored)
logs/             JSON logs (git-ignored)
scripts/          verify_env.py, check_sources.py, setup_venv.sh
docs/             RESEARCH_SOURCES.md
```

- `.gitignore` excludes `.venv`, `.env`, databases, logs, reports, data payloads,
  model weights, caches, credentials, keys and temporary files; `.gitkeep` files preserve
  empty directories.
- `.env.example` documents every supported `OSINT_*` variable; no real `.env` or secrets
  were created.
- `pyproject.toml`: build metadata, dependencies, dev extra, Ruff, Mypy (strict), Pytest
  and coverage configuration.
- `.pre-commit-config.yaml`: hygiene hooks plus project-pinned Ruff and Mypy.
- `pip.conf` inside `.venv` sets `require-virtualenv = true`.

## Research sources

`config/sources.yaml` contains **59 sources, 55 enabled**, validated by Pydantic models and
covered by tests. `docs/RESEARCH_SOURCES.md` documents access methods, auth and rate limits.
Every URL was probed live on 2026-12-06:

- 55/55 enabled sources reachable.
- Two APIs returned HTTP 429 during the check but are reachable and expected to work with
  backoff: Semantic Scholar (shared 1 rps pool) and GDELT (15-minute index).
- Four sources are documented but disabled for legitimate reasons: US State Department
  (403 to non-browser clients), Chatham House (403 bot protection), RAND (valid Atom feed
  currently empty), ReliefWeb (network blocked as bot activity).

## Verification results

| Check | Command | Result |
|---|---|---|
| Python | `.venv/bin/python --version` | 3.15.2 |
| pip integrity | `.venv/bin/pip check` | no broken requirements |
| Import | `.venv/bin/python -m osint_monitor.cli --check-sources` | 59 sources, 55 enabled |
| Environment | `.venv/bin/python scripts/verify_env.py` | **15/15 checks passed** |
| Tests | `.venv/bin/pytest -q` | **12 passed** |
| Lint | `.venv/bin/ruff check .` | All checks passed |
| Format | `.venv/bin/ruff format --check .` | 15 files formatted |
| Types | `.venv/bin/mypy src tests scripts` | no issues in 12 files |
| Pre-commit | `.venv/bin/pre-commit run --all-files` | all 12 hooks passed |
| Sources (live) | `.venv/bin/python scripts/check_sources.py --live` | **55/55 reachable** |
| Ollama API | `curl 127.0.0.1:11434/api/version` | 0.40.21 |
| Local inference | `verify_env.py` JSON check | valid JSON, 100% GPU |
| OpenCode → Ollama | `opencode run -m ollama/qwen2.5-coder:3b` | `OK` |
| VS Code | settings + `--list-extensions` | interpreter pinned, 4 extensions |
| Git | `git status` / hooks | repo initialised, hooks installed |

### Non-fatal issues encountered and fixed

1. **Python 3.15 + macOS `UF_HIDDEN`:** dot-directories on this machine can carry the
   macOS hidden flag; Python 3.15 skips hidden `*.pth` files, silently breaking the
   editable install (`ModuleNotFoundError`). Fixed with `chflags -R nohidden .venv` and a
   `sitecustomize.py` safety net; both are reproduced by `scripts/setup_venv.sh`.
2. **Hatchling metadata build failed** until `README.md` existed — created the README.
3. **Ollama started manually was killed with the shell.** Replaced with a LaunchAgent so
   the service survives and starts at login.
4. **Research endpoints changed in 2026:** old IMF host no longer resolves (switched to
   `api.imf.org` SDMX 2.1); OECD structure requests need `format=json-structure-2.0.0`;
   EEAS/NATO/Council/OECD public RSS is gone or broken (documented as HTML sources).
5. **Pre-commit skipped files before staging** — staged the tree first, then ran hooks.

## Remaining blockers (need your input)

1. **Git author identity.** No `~/.gitconfig` exists and I will not invent personal data.
   ```bash
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   ```
   The repository is initialised on branch `main`, all files are staged, and
   pre-commit is installed; once identity is set, `git commit -m "Initial environment"`.

2. **GitHub remote URL.** The local repo has no remote (no URL was available on this
   machine and no GitHub CLI account is signed in). Add the existing repository:
   ```bash
   git remote add origin git@github.com:<owner>/<repo>.git   # or https://...
   git push -u origin main
   ```
   No duplicate repository was created, and nothing was pushed.

## Startup instructions

```bash
cd ~/Documents/Standardprosjekt
source .venv/bin/activate

# 1. Health checks
python scripts/verify_env.py
python -m osint_monitor.cli --check-sources

# 2. Quality gates
ruff check . && ruff format --check . && mypy src tests scripts && pytest

# 3. Local AI
launchctl print gui/$(id -u)/com.ollama.serve | grep state   # running
ollama list                                                  # qwen2.5-coder:3b
```

Open VS Code in this folder; the Python interpreter is already pinned to
`.venv/bin/python` and Pytest/Ruff/Mypy are wired through `.vscode/settings.json`.

Ollama starts automatically at login. If it is ever stopped:
`launchctl kickstart -k gui/$(id -u)/com.ollama.serve`. The API is
`http://127.0.0.1:11434`; OpenCode points at `http://127.0.0.1:11434/v1`.

## Disk footprint

| Component | Size |
|---|---:|
| Ollama model (`qwen2.5-coder:3b`) | 1.8 GB |
| Ollama.app | 708 MB |
| `.venv` | 172 MB |
| Free disk at end of setup | ~10 GB |

With ~10 GB free, avoid pulling additional large models without removing one first.

## Security notes

- No credentials, API keys or tokens were written to the repository or this document.
- `.env` is git-ignored; only `.env.example` is tracked.
- All enabled sources are free and require no paid authentication.
- Sources that block automated clients were disabled rather than circumvented.
