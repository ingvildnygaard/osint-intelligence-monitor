#!/usr/bin/env bash
# Inspect the installed daily launchd agent and recent pipeline logs.
# Exit code 0 only when the agent is installed, loaded and the plist is valid.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

LABEL="${OSINT_LAUNCHD_LABEL:-com.osintmonitor.daily}"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UID_VALUE="$(id -u)"
LOG_DIR="$ROOT_DIR/logs"
PYTHON="$ROOT_DIR/.venv/bin/python"

status=0

echo "OSINT daily scheduler status"
echo "  label: $LABEL"
echo "  user:  $(id -un) (uid $UID_VALUE)"
echo

if [[ -x "$PYTHON" ]]; then
  echo "[ok] python: $PYTHON"
else
  echo "[FAIL] python interpreter missing: $PYTHON"
  status=1
fi

if [[ -f "$PLIST" ]]; then
  if plutil -lint "$PLIST" >/dev/null; then
    echo "[ok] plist: $PLIST"
  else
    echo "[FAIL] plist is invalid: $PLIST"
    status=1
  fi
else
  echo "[FAIL] plist not installed: $PLIST"
  status=1
fi

STATUS_FILE="$(mktemp "${TMPDIR:-/tmp}/osint_launchctl.XXXXXX")"
trap 'rm -f "$STATUS_FILE"' EXIT
if launchctl print "gui/$UID_VALUE/$LABEL" >"$STATUS_FILE" 2>&1; then
  echo "[ok] launchd job is loaded"
  # Show the scheduler-relevant subset of launchctl's output.
  grep -E "state =|program =|path =|last exit code|runs =|next fire" "$STATUS_FILE" \
    | sed 's/^/     /' || true
else
  echo "[FAIL] launchd job is not loaded"
  status=1
fi

if [[ -f "$PLIST" ]]; then
  echo
  echo "Schedule:"
  plutil -extract StartCalendarInterval xml1 -o - "$PLIST" 2>/dev/null \
    | grep -E "<key>|<integer>" | sed 's/^/     /' || true
fi

echo
if [[ -f "$LOG_DIR/scheduler.log" ]]; then
  echo "Recent scheduler log lines ($LOG_DIR/scheduler.log):"
  tail -n 5 "$LOG_DIR/scheduler.log" | sed 's/^/     /'
else
  echo "No scheduler.log yet (the job has not produced output)."
fi

if [[ -f "$LOG_DIR/launchd.err.log" ]]; then
  echo
  echo "Recent launchd stderr ($LOG_DIR/launchd.err.log):"
  tail -n 5 "$LOG_DIR/launchd.err.log" | sed 's/^/     /'
fi

exit "$status"
