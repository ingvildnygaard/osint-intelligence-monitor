#!/usr/bin/env bash
# Install (or reinstall) the per-user launchd agent that runs the OSINT
# pipeline every day at 07:00 local time.
#
# The job runs as the current user. No username is guessed or hard-coded: the
# agent is written to the current user's ~/Library/LaunchAgents and loaded into
# that user's GUI domain.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

LABEL="${OSINT_LAUNCHD_LABEL:-com.osintmonitor.daily}"
PYTHON="${PYTHON:-$ROOT_DIR/.venv/bin/python}"
TEMPLATE="$SCRIPT_DIR/com.osintmonitor.daily.plist.template"
AGENT_DIR="$HOME/Library/LaunchAgents"
PLIST="$AGENT_DIR/$LABEL.plist"
LOG_DIR="$ROOT_DIR/logs"
STDOUT_LOG="$LOG_DIR/launchd.out.log"
STDERR_LOG="$LOG_DIR/launchd.err.log"

if [[ ! -x "$PYTHON" ]]; then
  echo "error: Python interpreter not found: $PYTHON" >&2
  echo "hint: run scripts/setup_venv.sh first" >&2
  exit 1
fi
if [[ ! -f "$TEMPLATE" ]]; then
  echo "error: plist template missing: $TEMPLATE" >&2
  exit 1
fi
if [[ ! -f "$SCRIPT_DIR/run_daily_pipeline.sh" ]]; then
  echo "error: run_daily_pipeline.sh missing" >&2
  exit 1
fi

mkdir -p "$AGENT_DIR" "$LOG_DIR"

# Render absolute paths into the template. Paths are XML-escaped for the two
# characters that can legally appear in common filesystem paths.
xml_escape() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
}

REPO_XML="$(xml_escape "$ROOT_DIR")"
PYTHON_XML="$(xml_escape "$PYTHON")"
HOME_XML="$(xml_escape "$HOME")"
STDOUT_XML="$(xml_escape "$STDOUT_LOG")"
STDERR_XML="$(xml_escape "$STDERR_LOG")"

sed \
  -e "s|__LABEL__|$LABEL|g" \
  -e "s|__REPO_DIR__|$REPO_XML|g" \
  -e "s|__PYTHON__|$PYTHON_XML|g" \
  -e "s|__HOME__|$HOME_XML|g" \
  -e "s|__STDOUT__|$STDOUT_XML|g" \
  -e "s|__STDERR__|$STDERR_XML|g" \
  "$TEMPLATE" > "$PLIST"

if ! plutil -lint "$PLIST" >/dev/null; then
  echo "error: generated plist failed validation: $PLIST" >&2
  exit 1
fi

UID_VALUE="$(id -u)"

# Replace any previous registration, then load the new definition.
launchctl bootout "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$UID_VALUE" "$PLIST"
launchctl enable "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true

echo "Installed launchd agent: $LABEL"
echo "  plist:     $PLIST"
echo "  python:    $PYTHON"
echo "  repo:      $ROOT_DIR"
echo "  schedule:  daily at 07:00 local time"
echo "  stdout:    $STDOUT_LOG"
echo "  stderr:    $STDERR_LOG"
echo
echo "Verify with: scripts/check_scheduler.sh"
echo "Run once now: launchctl kickstart -k gui/$UID_VALUE/$LABEL"
