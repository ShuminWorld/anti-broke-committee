#!/usr/bin/env bash
# Use a fresh Compose project and ephemeral host ports for every test run.
set -euo pipefail
cd "$(dirname "$0")/.."
project="abc-m0-test-$(cat /proc/sys/kernel/random/uuid)"
export POSTGRES_DB=abc POSTGRES_USER=abc
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD API_PORT=0 WEB_PORT=0 ABC_COLLECTION_ENABLED=false
compose=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
cleanup() {
  "${compose[@]}" down --volumes --rmi local
  docker image rm "$project-api-test" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker build --target test -t "$project-api-test" services/api
docker run --rm "$project-api-test" sh -ec 'ruff check . && ruff format --check . && pytest -q'
"${compose[@]}" up --build --wait --wait-timeout 120
api="http://$("${compose[@]}" port api 8000)"
web="http://$("${compose[@]}" port web 3000)"
curl -fsS "$web/" | grep -F '파산방지위원회' >/dev/null
curl -fsS "$web/health" | python3 -c 'import json,sys; assert json.load(sys.stdin) == {"service":"web","status":"ok"}'
expect_api() {
  local url=$1 status=$2 payload=$3
  python3 - "$url" "$status" "$payload" <<'PY'
import json
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

url, expected_status, expected_payload = sys.argv[1:]
try:
    response = urlopen(url, timeout=8)
except HTTPError as exc:
    response = exc
with response:
    assert response.status == int(expected_status), response.status
    assert json.load(response) == json.loads(expected_payload)
PY
}
ready='{"status":"ok","database":"up"}'
expect_api "$api/health" 200 "$ready"
expect_api "$api/api/v1/health" 200 "$ready"
"${compose[@]}" exec -T api alembic upgrade head
"${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U abc -d abc -c 'CREATE TABLE m0_probe (id integer PRIMARY KEY); INSERT INTO m0_probe VALUES (1);'
"${compose[@]}" stop db
expect_api "$api/api/v1/health" 503 '{"status":"unavailable","database":"down"}'
"${compose[@]}" up -d --wait --wait-timeout 120 db api
expect_api "$api/api/v1/health" 200 "$ready"
test "$("${compose[@]}" exec -T db psql -At -U abc -d abc -c 'SELECT id FROM m0_probe')" = 1
"${compose[@]}" stop worker
test "$(docker inspect --format '{{.State.ExitCode}}' "$("${compose[@]}" ps -aq worker)")" = 0
"${compose[@]}" logs worker | grep -F 'ABC worker stopped' >/dev/null
"${compose[@]}" up -d --wait worker
"${compose[@]}" ps
echo 'M0 smoke passed: web, API, migration, DB outage/recovery and persistence, worker stop/restart.'
