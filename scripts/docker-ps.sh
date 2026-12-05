#!/usr/bin/env bash
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
"$DOCKER" ps --format '{{.Names}} {{.Status}}' | head -10
"$DOCKER" exec callus-session sh -c 'echo DISPLAY=$DISPLAY; which xclip; pgrep -af "agent.main|Xvfb|xclip" | head -10'
