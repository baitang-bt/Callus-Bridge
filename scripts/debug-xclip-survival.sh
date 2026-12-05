#!/usr/bin/env bash
# Compare xclip -loops variants inside callus-session (who burns selection requests).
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

def trial(args, label, do_read=True):
    p = subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    time.sleep(0.5)
    print(label, "poll_0.5", p.poll(), "pid", p.pid, flush=True)
    if p.poll() is None:
        if do_read:
            try:
                out = subprocess.run(
                    ["xclip","-selection","clipboard","-o","-t","image/gif"],
                    capture_output=True,
                    timeout=2,
                )
                print(label, "read_len", len(out.stdout), "poll_after_read", p.poll(), flush=True)
            except Exception as e:
                print(label, "read_err", e, "poll", p.poll(), flush=True)
            time.sleep(0.3)
            print(label, "poll_0.3_more", p.poll(), flush=True)
        try:
            p.kill()
            p.wait(timeout=2)
        except Exception as e:
            print(label, "kill", e, flush=True)
    else:
        err = (p.stderr.read() or b"").decode(errors="replace")[:200]
        print(label, "exited early rc", p.returncode, "err", repr(err), flush=True)

base = ["xclip","-selection","clipboard","-t","image/gif","-i","/tmp/t.gif"]
trial(base + ["-loops","1"], "loops1")
trial(base + ["-loops","3"], "loops3")
trial(base + ["-loops","20"], "loops20")
trial(base, "noloops", do_read=False)
print("clip_procs:", flush=True)
print(subprocess.getoutput("ps -ef | grep -E \"[x]clip|[c]lipman|[c]lipboard|[x]sel\" || true"), flush=True)
print("done", flush=True)
PY
'''
try:
    r = subprocess.run([docker, "exec", name, "sh", "-c", inner], timeout=25)
    raise SystemExit(r.returncode)
except subprocess.TimeoutExpired:
    print("debug-xclip-survival: host timeout", file=sys.stderr)
    raise SystemExit(124)
HOST
