#!/usr/bin/env bash
# Exercise agent._clipboard_hold_image inside the container with a real GIF.
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
GIF_HOST="${1:-/Users/max/Documents/Agent/projects/org/potatoblock/WeJamBot/data/stickers/drinking_tea.gif}"
"$DOCKER" cp "$GIF_HOST" "$NAME:/tmp/hold_probe.gif"
python3 - "$DOCKER" "$NAME" <<'HOST'
import subprocess, sys
docker, name = sys.argv[1], sys.argv[2]
inner = r'''
pids=$(pgrep -x xclip || true)
[ -n "$pids" ] && kill -9 $pids 2>/dev/null || true
sleep 0.2
cd /opt/callus
/opt/callus/venv/bin/python - <<'PY'
import time
from pathlib import Path
from agent import chat
path = Path("/tmp/hold_probe.gif")
chat._last_xclip_proc = None
t0 = time.time()
proc, err = chat._clipboard_hold_image(path, "image/gif")
print("err", repr(err), "proc", proc, "pid", getattr(proc, "pid", None), "poll", None if proc is None else proc.poll(), "t", round(time.time()-t0, 2), flush=True)
print("xclips", __import__("subprocess").getoutput("pgrep -a xclip || true"), flush=True)
if proc is not None:
    chat._finish_xclip(proc)
print("done", flush=True)
PY
'''
try:
    r = subprocess.run([docker, "exec", name, "sh", "-c", inner], timeout=30)
    raise SystemExit(r.returncode)
except subprocess.TimeoutExpired:
    print("debug-hold-image: host timeout", file=sys.stderr)
    raise SystemExit(124)
HOST
