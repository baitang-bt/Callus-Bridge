#!/usr/bin/env bash
# Run a short command in callus-session with an outer timeout (macOS-safe).
set -euo pipefail
DOCKER="${DOCKER_BIN:-/Applications/Docker.app/Contents/Resources/bin/docker}"
NAME="${CALLUS_NAME:-callus-session}"
TIMEOUT_S="${1:-15}"
shift
python3 - "$TIMEOUT_S" "$DOCKER" "$NAME" "$@" <<'PY'
import subprocess, sys
limit = float(sys.argv[1])
cmd = [sys.argv[2], "exec", sys.argv[3], *sys.argv[4:]]
try:
    r = subprocess.run(cmd, timeout=limit)
    raise SystemExit(r.returncode)
except subprocess.TimeoutExpired:
    print("docker-exec-quick: timed out after", limit, "s", file=sys.stderr)
    raise SystemExit(124)
PY
