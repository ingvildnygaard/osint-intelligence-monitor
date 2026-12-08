#!/usr/bin/env bash
# Run one OSINT collection + analysis + reporting cycle.
#
# Designed for launchd but safe to run manually. All paths are resolved from
# this script's own location, so no username or absolute checkout path is
# hard-coded. Extra arguments are passed through to the scheduler, e.g.:
#
#   scripts/run_daily_pipeline.sh --web
#   scripts/run_daily_pipeline.sh --no-ai --no-report
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PYTHON="${PYTHON:-$ROOT_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  echo "error: Python interpreter not found or not executable: $PYTHON" >&2
  echo "hint: create the environment first with scripts/setup_venv.sh" >&2
  exit 1
fi

mkdir -p "$ROOT_DIR/logs"

# launchd starts jobs with a minimal environment; make the runtime predictable.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"
export PYTHONUNBUFFERED=1
export PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

# Optional defaults can be overridden from the environment without editing the
# script (useful for manual runs and tests).
DEFAULT_ARGS=()
if [[ "${OSINT_WEB_SEARCH:-0}" == "1" ]]; then
  DEFAULT_ARGS+=(--web)
fi
if [[ "${OSINT_AI:-1}" == "0" ]]; then
  DEFAULT_ARGS+=(--no-ai)
fi

cd "$ROOT_DIR"

# Pre-flight checks. Neither is fatal: local data and previously collected
# reports remain usable without the network or a model. They make failures
# explicit in the scheduler log instead of silently producing thin output.
if curl -sSf --max-time 10 https://example.com -o /dev/null >/dev/null 2>&1; then
  echo "[preflight] internet reachable"
else
  echo "[preflight] warning: internet check failed; collection may be incomplete" >&2
fi

if [[ "${OSINT_AI:-1}" != "0" ]]; then
  OLLAMA_BASE="$("$PYTHON" - <<'PY' 2>/dev/null || true
from osint_monitor.config import load_settings

print(load_settings().ollama_base_url)
PY
)"
  OLLAMA_BASE="${OLLAMA_BASE:-http://127.0.0.1:11434}"
  if curl -sSf --max-time 5 "${OLLAMA_BASE%/}/api/tags" >/dev/null 2>&1; then
    echo "[preflight] Ollama reachable at $OLLAMA_BASE"
  else
    echo "[preflight] warning: Ollama unavailable at $OLLAMA_BASE; running with --no-ai" >&2
    DEFAULT_ARGS+=(--no-ai)
  fi
fi

# Retry once on a non-zero exit. Collection and persistence are idempotent;
# a transient network or model failure often succeeds on the second attempt.
MAX_ATTEMPTS="${OSINT_MAX_ATTEMPTS:-2}"
RETRY_DELAY="${OSINT_RETRY_DELAY_SECONDS:-60}"
attempt=1
while true; do
  echo "[run] attempt $attempt/$MAX_ATTEMPTS at $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  # macOS ships Bash 3.2, where expanding an empty array under `set -u` errors.
  # The `${arr[@]+...}` form expands to nothing when the array is unset/empty.
  if "$PYTHON" -m osint_monitor.scheduler --run-now \
    ${DEFAULT_ARGS[@]+"${DEFAULT_ARGS[@]}"} "$@"; then
    echo "[run] completed successfully at $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    exit 0
  fi
  if [[ "$attempt" -ge "$MAX_ATTEMPTS" ]]; then
    echo "[run] failed after $attempt attempt(s) at $(date -u '+%Y-%m-%dT%H:%M:%SZ')" >&2
    exit 1
  fi
  attempt=$((attempt + 1))
  echo "[run] retrying in ${RETRY_DELAY}s" >&2
  sleep "$RETRY_DELAY"
done
