#!/usr/bin/env bash
set -euo pipefail
DOCKER=/Applications/Docker.app/Contents/Resources/bin/docker
NAME=callus-session
# inject a quick debug: run send path pieces inside container
"$DOCKER" exec "$NAME" sh -c '
pkill -f "xclip -selection clipboard" || true
python3 - <<PY
import os, time, subprocess
os.environ["DISPLAY"]=":77"
print("display", os.environ["DISPLAY"])
# write tiny gif
open("/tmp/t.gif","wb").write(b"GIF89a" + b"\x00"*40)
t0=time.time()
p=subprocess.Popen(["xclip","-selection","clipboard","-t","image/gif","-i","/tmp/t.gif","-loops","1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
time.sleep(0.2)
print("xclip poll", p.poll(), "elapsed", round(time.time()-t0,2))
# request selection once (simulates paste consumer)
out=subprocess.run(["xclip","-selection","clipboard","-o","-t","image/gif"], capture_output=True, timeout=5)
print("read clipboard", len(out.stdout), "rc", out.returncode, "elapsed", round(time.time()-t0,2))
try:
    p.wait(timeout=3)
    print("xclip exited", p.returncode)
except Exception as e:
    print("xclip wait", e)
    p.kill()
print("done", round(time.time()-t0,2))
PY
'
