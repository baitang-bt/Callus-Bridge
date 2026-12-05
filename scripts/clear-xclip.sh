#!/usr/bin/env bash
# Ops helper: clear leftover clipboard xclip PIDs inside callus-session.
# Prefer agent-side _finish_xclip (exact PID). This is for stuck orphans only.
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
"$DOCKER" exec -u 0 "$NAME" sh -c '
pids=$(pgrep -f "xclip -selection clipboard" || true)
if [ -n "$pids" ]; then
  echo "killing pids: $pids"
  kill $pids 2>/dev/null || true
  sleep 0.2
  kill -9 $pids 2>/dev/null || true
fi
pgrep -af xclip || echo no-xclip
'
