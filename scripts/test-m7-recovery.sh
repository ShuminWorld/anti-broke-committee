#!/usr/bin/env bash
# Start a disposable stack, inject process exits, and wait for Docker's restart policy.
set -euo pipefail
cd "$(dirname "$0")/.."
project="abc-m7-recovery-$(cat /proc/sys/kernel/random/uuid)"
state_dir=$(mktemp -d)
export ABC_BACKUP_STATE_DIR="$state_dir" API_PORT=0 WEB_PORT=0
export POSTGRES_USER=abc POSTGRES_DB=abc TELEGRAM_ENABLED=false ABC_COLLECTION_ENABLED=false
unset TELEGRAM_BOT_TOKEN TELEGRAM_ALLOWED_CHAT_ID
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD
compose=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
cleanup() {
  "${compose[@]}" down --volumes --rmi local
  rmdir "$state_dir"
}
trap cleanup EXIT
"${compose[@]}" up -d --build --wait --wait-timeout 180
"${compose[@]}" exec -T api alembic upgrade head
db() { "${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -At -U abc -d abc -c "$1"; }
db "CREATE TABLE m7_recovery(id integer PRIMARY KEY); INSERT INTO m7_recovery VALUES(1)"

api_addr=$("${compose[@]}" port api 8000)
web_addr=$("${compose[@]}" port web 3000)
[[ $api_addr == 127.0.0.1:* && $web_addr == 127.0.0.1:* ]]
for service in worker db; do
  id=$("${compose[@]}" ps -q "$service")
  [[ $(docker inspect -f '{{len .HostConfig.PortBindings}}' "$id") == 0 ]]
done
# No web relay to FastAPI documentation, arbitrary DB commands or restore endpoints.
for path in /api/openapi.json /api/v1/admin /api/v1/backup/restore; do
  [[ $(curl --max-time 10 -sS -o /dev/null -w '%{http_code}' "http://$web_addr$path") == 404 ]]
  [[ $(curl --max-time 10 -sS -X POST -o /dev/null -w '%{http_code}' "http://$web_addr$path") == 404 ]]
done

for service in db api web worker; do
  id=$("${compose[@]}" ps -q "$service")
  previous=$(docker inspect -f '{{.RestartCount}}' "$id")
  if [[ $service == db ]]; then
    # Simulate a database crash. Only this project's temporary DB is addressed.
    "${compose[@]}" exec -T -u postgres db sh -c 'pg_ctl -D "$PGDATA" -m immediate stop' || :
  else
    "${compose[@]}" exec -T "$service" sh -c 'kill -TERM 1' || :
  fi
  for ((waited=0; waited<120; waited++)); do
    read -r restarts running health < <(docker inspect -f '{{.RestartCount}} {{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}running{{end}}' "$id")
    if ((restarts > previous)) && [[ $running == true && $health =~ ^(healthy|running)$ ]]; then
      break
    fi
    sleep 1
  done
  ((waited < 120)) || { echo "$service did not recover" >&2; exit 1; }
  echo "$service recovered automatically ($restarts restart(s))"
done
# Docker can reassign ephemeral test ports when a container restarts.
api_addr=$("${compose[@]}" port api 8000)
web_addr=$("${compose[@]}" port web 3000)
[[ $api_addr == 127.0.0.1:* && $web_addr == 127.0.0.1:* ]]
curl -fsS --max-time 10 "http://$api_addr/api/v1/health" | python3 -c 'import json, sys; assert json.load(sys.stdin) == {"status":"ok","database":"up"}'
curl -fsS --max-time 10 "http://$web_addr/health" | python3 -c 'import json, sys; assert json.load(sys.stdin)["status"] == "ok"'
[[ $(db "SELECT id FROM m7_recovery") == 1 ]]
echo "M7 restart recovery, database persistence and private listener checks passed"
