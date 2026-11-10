#!/usr/bin/env bash
# Isolated PostgreSQL tests. Removes only this run's resources.
set -euo pipefail
cd "$(dirname "$0")/.."
project="abc-m1-test-$(cat /proc/sys/kernel/random/uuid)"
export POSTGRES_DB=abc POSTGRES_USER=abc
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD WEB_PORT=0 API_PORT=0
export PGPASSWORD="$POSTGRES_PASSWORD"
compose=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
cleanup() {
  "${compose[@]}" down --volumes --rmi local
  docker image rm "$project-api-test" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker build --target test -t "$project-api-test" services/api
"${compose[@]}" up -d --wait --wait-timeout 120 db
network="$project"_default
envs=(-e PGHOST=db -e PGPORT=5432 -e PGUSER=abc -e PGDATABASE=abc -e PGPASSWORD)
docker run --rm --network "$network" "${envs[@]}" "$project-api-test" alembic upgrade head
docker run --rm --network "$network" "${envs[@]}" -e ABC_TEST_DB=1 "$project-api-test" sh -ec 'ruff check . && ruff format --check . && pytest -q'
echo 'M1 database integration passed'
