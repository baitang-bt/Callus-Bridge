#!/usr/bin/env bash
set -euo pipefail
DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
NAME=${CALLUS_NAME:-callus-session}
echo "== env =="
"$DOCKER" exec "$NAME" sh -c 'echo DISPLAY=$DISPLAY; which xclip; xclip -version 2>&1 | head -3; ls -la /tmp/.X11-unix 2>&1; ps aux | grep -E "Xvfb|xclip" | grep -v grep'
echo "== quick xclip write (5s) =="
"$DOCKER" exec "$NAME" sh -c 'printf "GIF89a" > /tmp/t.gif; timeout 5 xclip -selection clipboard -t image/gif -i /tmp/t.gif -verbose; echo exit=$?' 2>&1 || echo "xclip_status=$?"
echo "== with -loops 1 =="
"$DOCKER" exec "$NAME" sh -c 'printf "GIF89a" > /tmp/t.gif; timeout 3 xclip -selection clipboard -t image/gif -i /tmp/t.gif -loops 1 -verbose & XP=$!; sleep 0.3; timeout 2 xclip -selection clipboard -o -t TARGETS; wait $XP; echo loops_exit=$?' 2>&1 || true
