#!/usr/bin/env bash
DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
"$DOCKER" exec -u 0 callus-session sh -c 'pkill -f "xclip -selection clipboard" || true; sleep 0.2; ps aux | grep xclip | grep -v grep || echo no-xclip'
