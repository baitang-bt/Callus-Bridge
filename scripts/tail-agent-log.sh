#!/usr/bin/env bash
set -euo pipefail
DOCKER="${DOCKER_BIN:-}"
if [[ -z "$DOCKER" ]]; then
  if command -v docker >/dev/null 2>&1; then DOCKER=$(command -v docker)
  elif [[ -x /Applications/Docker.app/Contents/Resources/bin/docker ]]; then DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
  else echo "no docker"; exit 127; fi
fi
NAME=${CALLUS_NAME:-callus-session}
"$DOCKER" exec "$NAME" sh -c 'tail -n '"${1:-50}"' /data/home/agent.log 2>/dev/null'
