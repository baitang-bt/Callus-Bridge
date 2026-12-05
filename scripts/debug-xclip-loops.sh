#!/usr/bin/env bash
# Verify xclip -loops 1 serves one clipboard read then exits inside callus-session.
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
"$DOCKER" exec "$NAME" sh -c '
pids=$(pgrep -f "xclip -selection clipboard" || true)
[ -n "$pids" ] && kill $pids 2>/dev/null || true
python3 - <<PY
import os, time, subprocess
os.environ["DISPLAY"] = ":77"
open("/tmp/t.gif","wb").write(b"GIF89a" + b"\x00"*40)
t0 = time.time()
p = subprocess.Popen(
    ["xclip","-selection","clipboard","-t","image/gif","-i","/tmp/t.gif","-loops","1"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
time.sleep(0.2)
print("poll_before_read", p.poll(), "t", round(time.time()-t0, 2))
out = subprocess.run(
    ["xclip","-selection","clipboard","-o","-t","image/gif"],
    capture_output=True,
    timeout=5,
)
print("read_len", len(out.stdout), "rc", out.returncode, "t", round(time.time()-t0, 2))
try:
    print("xclip_exit", p.wait(timeout=3), "t", round(time.time()-t0, 2))
except Exception as exc:
    print("wait_fail", exc)
    p.kill()
print("ok")
PY
'
