#!/usr/bin/env bash
# Run a single operational job from the trusted Docker host.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
  collect:?*)
    exec docker compose exec -T worker python -m abc_api.collection_schedule "${1#collect:}" ;;
  backup) exec systemctl start abc-backup.service ;;
  *) echo 'Usage: bash scripts/run-job.sh collect:<catalog indicator ID> | backup' >&2; exit 2 ;;
esac
