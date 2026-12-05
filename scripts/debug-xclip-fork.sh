#!/usr/bin/env bash
# See whether xclip forks (parent exits, child holds selection).
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
python3 - "$DOCKER" "$NAME" <<'HOST'
import subprocess, sys
docker, name = sys.argv[1], sys.argv[2]
inner = r'''
pids=$(pgrep -x xclip || true)
[ -n "$pids" ] && kill -9 $pids 2>/dev/null || true
sleep 0.3
python3 - <<'PY'
import os, time, subprocess, pathlib
os.environ["DISPLAY"] = ":77"
open("/tmp/t.gif","wb").write(b"GIF89a" + b"\x00"*40)
p = subprocess.Popen(
    ["xclip","-selection","clipboard","-t","image/gif","-i","/tmp/t.gif"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
print("popen_pid", p.pid, flush=True)
time.sleep(0.3)
print("poll", p.poll(), flush=True)
print("proc_exists", pathlib.Path(f"/proc/{p.pid}").exists(), flush=True)
print("children", subprocess.getoutput(f"pgrep -P {p.pid} || true"), flush=True)
print("all_xclip", subprocess.getoutput("pgrep -a xclip || true"), flush=True)
try:
    out = subprocess.run(
        ["xclip","-selection","clipboard","-o","-t","image/gif"],
        capture_output=True, timeout=2,
    )
    print("read_len", len(out.stdout), "poll_after_read", p.poll(), flush=True)
except Exception as e:
    print("read_err", e, flush=True)
print("all_xclip_after", subprocess.getoutput("pgrep -a xclip || true"), flush=True)
# cleanup by name of our file
for line in subprocess.getoutput("pgrep -a xclip || true").splitlines():
    if "/tmp/t.gif" in line:
        pid = int(line.split()[0])
        os.kill(pid, 9)
        print("killed", pid, flush=True)
print("done", flush=True)
PY
'''
try:
    r = subprocess.run([docker, "exec", name, "sh", "-c", inner], timeout=15)
    raise SystemExit(r.returncode)
except subprocess.TimeoutExpired:
    print("debug-xclip-fork: host timeout", file=sys.stderr)
    raise SystemExit(124)
HOST
