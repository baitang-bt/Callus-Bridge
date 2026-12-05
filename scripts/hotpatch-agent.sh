#!/usr/bin/env bash
# Copy host agent/ + wejam/ stubs into the running callus-session and restart agent.main.
# Keeps WeChat login (does not recreate the container).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${CALLUS_NAME:-callus-session}"

if [[ -z "${DOCKER_BIN:-}" ]]; then
  if command -v docker >/dev/null 2>&1; then
    DOCKER_BIN="$(command -v docker)"
  elif [[ -x /Applications/Docker.app/Contents/Resources/bin/docker ]]; then
    DOCKER_BIN=/Applications/Docker.app/Contents/Resources/bin/docker
  else
    echo "docker: command not found" >&2
    exit 127
  fi
fi

echo "hotpatch $NAME ← $ROOT/{agent,wejam}"
"$DOCKER_BIN" cp "$ROOT/agent/." "$NAME:/opt/callus/agent/"
"$DOCKER_BIN" cp "$ROOT/wejam/." "$NAME:/opt/callus/wejam/"
if ! "$DOCKER_BIN" exec "$NAME" grep -q "def SendImage" /opt/callus/agent/main.py; then
  echo "ERROR: SendImage still missing in container agent" >&2
  exit 1
fi
"$DOCKER_BIN" exec -u 0 "$NAME" pkill -f 'agent.main' || true
sleep 2
echo "agent restarted; recent log:"
"$DOCKER_BIN" exec "$NAME" sh -c 'tail -n 8 /data/home/agent.log 2>/dev/null || true'
echo "done"
