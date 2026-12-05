#!/usr/bin/env bash
# Paste GIF into a chat and dump newest bubbles (diagnose confirm failure).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
GIF_HOST="${1:-/Users/max/Documents/Agent/projects/org/potatoblock/WeJamBot/data/stickers/drinking_tea.gif}"
CHAT="${2:-文件传输助手}"
"$DOCKER" cp "$GIF_HOST" "$NAME:/tmp/paste_probe.gif"
"$DOCKER" cp "$ROOT/scripts/_paste_probe.py" "$NAME:/tmp/_paste_probe.py"
"$DOCKER" exec \
  -e "CALLUS_DEBUG_CHAT=$CHAT" \
  -e "PYTHONPATH=/opt/callus" \
  -e "DISPLAY=:77" \
  -w /opt/callus "$NAME" \
  /opt/callus/venv/bin/python /tmp/_paste_probe.py
