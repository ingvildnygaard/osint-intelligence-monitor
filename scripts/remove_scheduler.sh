#!/usr/bin/env bash
# Remove the per-user launchd agent installed by install_scheduler.sh.
# Safe to run repeatedly.
set -euo pipefail

LABEL="${OSINT_LAUNCHD_LABEL:-com.osintmonitor.daily}"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UID_VALUE="$(id -u)"

if launchctl print "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1; then
  launchctl bootout "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true
  echo "Unloaded launchd agent: $LABEL"
else
  echo "launchd agent not loaded: $LABEL"
fi

if [[ -f "$PLIST" ]]; then
  rm -f "$PLIST"
  echo "Removed plist: $PLIST"
else
  echo "No plist installed at: $PLIST"
fi
