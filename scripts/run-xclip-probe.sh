#!/usr/bin/env bash
# Copy a tiny probe into the container and verify xclip -loops 1 round-trip.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
PROBE_HOST="$ROOT/scripts/_xclip_probe.py"
cat > "$PROBE_HOST" <<'PY'
import os, time, subprocess
os.environ["DISPLAY"] = ":77"
open("/tmp/t.gif", "wb").write(b"GIF89a" + b"\x00" * 40)
t0 = time.time()
p = subprocess.Popen(
    [
        "xclip",
        "-selection",
        "clipboard",
        "-t",
        "image/gif",
        "-i",
        "/tmp/t.gif",
        "-loops",
        "1",
    ],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
time.sleep(0.2)
print("poll_before_read", p.poll(), "t", round(time.time() - t0, 2))
out = subprocess.run(
    ["xclip", "-selection", "clipboard", "-o", "-t", "image/gif"],
    capture_output=True,
    timeout=5,
)
print("read_len", len(out.stdout), "rc", out.returncode, "t", round(time.time() - t0, 2))
print("xclip_exit", p.wait(timeout=3), "t", round(time.time() - t0, 2))
print("ok")
PY
"$DOCKER" cp "$PROBE_HOST" "$NAME:/tmp/callus_xclip_probe.py"
"$DOCKER" exec "$NAME" /opt/callus/venv/bin/python /tmp/callus_xclip_probe.py
