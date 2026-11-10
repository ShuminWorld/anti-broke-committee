#!/usr/bin/env bash
# Publish the existing local web service inside the signed-in tailnet.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v tailscale >/dev/null
curl -fsS http://127.0.0.1:3000/health >/dev/null
state=$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["BackendState"])')
if [ "$state" != Running ]; then
  echo 'Tailscale authentication required. Run sudo tailscale up --accept-dns=false and open its login URL.'
  exit 1
fi
tailscale serve --bg http://127.0.0.1:3000
tailscale serve status
