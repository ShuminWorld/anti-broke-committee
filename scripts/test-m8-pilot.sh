#!/usr/bin/env bash
# Exercise the evaluator with a disposable DB and a single day of fixture data.
set -euo pipefail
cd "$(dirname "$0")/.."
export POSTGRES_USER=abc POSTGRES_DB=abc
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD ABC_COLLECTION_ENABLED=false TELEGRAM_ENABLED=false
project="abc-m8-pilot-test-$(cat /proc/sys/kernel/random/uuid)"
compose=(docker compose --env-file /dev/null -f compose.yaml -p "$project")
cleanup() { "${compose[@]}" down --volumes --rmi local; }
trap cleanup EXIT
"${compose[@]}" build api
"${compose[@]}" up -d --wait db
"${compose[@]}" run --rm --no-deps -T api alembic upgrade head
"${compose[@]}" run --rm --no-deps -T \
  -e PYTHONPATH=/app -v "$PWD/scripts:/pilot:ro" api python /pilot/test-m8-pilot.py
