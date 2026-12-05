#!/usr/bin/env bash
set -euo pipefail
DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
NAME=${CALLUS_NAME:-callus-session}
"$DOCKER" exec "$NAME" grep -n "$1" /opt/callus/agent/chat.py /opt/callus/agent/input.py /opt/callus/agent/main.py 2>/dev/null | head -40
