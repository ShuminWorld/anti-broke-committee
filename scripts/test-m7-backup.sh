#!/usr/bin/env bash
# Real PostgreSQL recovery in a fresh Compose project; no Telegram credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="abc-backup-test-$(cat /proc/sys/kernel/random/uuid)"
export COMPOSE_ENV_FILES=/dev/null TELEGRAM_ENABLED=false TELEGRAM_BOT_TOKEN='' TELEGRAM_ALLOWED_CHAT_ID=''
export POSTGRES_USER=abc POSTGRES_DB=abc POSTGRES_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 32)
temp=$(mktemp -d)
export ABC_BACKUP_STATE_DIR="$temp/state" ABC_BACKUP_PRIMARY_DIR="$temp/primary"
export ABC_BACKUP_REPLICA_DIR="$temp/replica" ABC_BACKUP_ALLOW_SAME_DEVICE=true
cleanup() {
  docker compose down --volumes
  rm -rf -- "$temp"
}
trap cleanup EXIT
mkdir -m 700 "$ABC_BACKUP_REPLICA_DIR"
docker compose up -d --wait --wait-timeout 120 db
psql=(docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U abc)
"${psql[@]}" -d abc -c "CREATE TABLE m7_proof (seq int GENERATED ALWAYS AS IDENTITY, name text); INSERT INTO m7_proof(name) VALUES ('복구 검증'), ('second');"
python3 scripts/backup.py
bundle=$(find "$ABC_BACKUP_REPLICA_DIR" -name 'abc-*' -maxdepth 1 -type d)
python3 scripts/restore.py "$bundle" --new-db abc_restore_test
test "$("${psql[@]}" -d abc_restore_test -Atc 'SELECT name FROM m7_proof ORDER BY seq LIMIT 1')" = '복구 검증'
test "$("${psql[@]}" -d abc_restore_test -Atc "INSERT INTO m7_proof(name) VALUES ('another') RETURNING seq" | head -1)" = 3
if python3 scripts/restore.py "$bundle" --new-db abc_restore_test >"$temp/expected-refusal.log" 2>&1; then exit 1; fi
# Idempotent second run, then inject corruption into the temporary replica.
python3 scripts/backup.py
python3 -c 'import json,os; s=json.load(open(os.environ["ABC_BACKUP_STATE_DIR"]+"/backup.json")); assert s["status"]=="SUCCESS" and s["restore_verified"] and s["replica_verified"]'
printf X >> "$bundle/database.dump"
if python3 scripts/backup.py; then exit 1; fi
python3 -c 'import json,os; s=json.load(open(os.environ["ABC_BACKUP_STATE_DIR"]+"/backup.json")); assert s["status"]=="FAILED" and s["error_code"]=="BACKUP_REPLICA" and s["last_success_at"] and s["last_failure_at"]'
# A matching checksum alone cannot prove that PostgreSQL can restore the data.
for copy in "$bundle" "$ABC_BACKUP_PRIMARY_DIR/$(basename "$bundle")"; do
  printf 'not a PostgreSQL dump' > "$copy/database.dump"
  sha256sum "$copy/database.dump" | cut -d' ' -f1 > "$copy/sha256"
done
if python3 scripts/backup.py; then exit 1; fi
python3 -c 'import json,os; s=json.load(open(os.environ["ABC_BACKUP_STATE_DIR"]+"/backup.json")); assert s["error_code"]=="BACKUP_VERIFY" and s["replica_verified"] and not s["restore_verified"]'
python3 scripts/test-m7-backup-unit.py
echo 'M7 isolated backup/replication/restore and failure checks passed'
