#!/usr/bin/env bash
# Confirm xclip without -loops stays alive under WeChat clipboard probing.
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
python3 - "$DOCKER" "$NAME" <<'HOST'
import subprocess, sys
docker, name = sys.argv[1], sys.argv[2]
inner = r'''
pids=$(pgrep -x xclip || true)
[ -n "$pids" ] && kill -9 $pids 2>/dev/null || true
sleep 0.2
python3 - <<'PY'
import os, time, subprocess
os.environ["DISPLAY"] = ":77"
open("/tmp/t.gif","wb").write(b"GIF89a" + b"\x00"*40)
p = subprocess.Popen(
    ["xclip","-selection","clipboard","-t","image/gif","-i","/tmp/t.gif"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
time.sleep(1.0)
print("poll_1s", p.poll(), "pid", p.pid, flush=True)
try:
    out = subprocess.run(
        ["xclip","-selection","clipboard","-o","-t","image/gif"],
        capture_output=True,
        timeout=2,
    )
    print("read_len", len(out.stdout), "poll_after", p.poll(), flush=True)
except Exception as e:
    print("read_err", e, "poll", p.poll(), flush=True)
time.sleep(0.5)
print("poll_still", p.poll(), flush=True)
p.kill()
p.wait(timeout=2)
print("ok", flush=True)
PY
'''
try:
    r = subprocess.run([docker, "exec", name, "sh", "-c", inner], timeout=20)
    raise SystemExit(r.returncode)
except subprocess.TimeoutExpired:
    print("debug-xclip-noloops: host timeout", file=sys.stderr)
    raise SystemExit(124)
HOST
