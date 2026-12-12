#!/usr/bin/env bash
# Restore a dump made by scripts/backup.sh. This REPLACES the current database contents.
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -eq 1 ] || { echo "usage: $0 <backup.sql.gz>" >&2; exit 2; }
read -r -p "Replace the production database with $1? Type 'yes': " ok
[ "$ok" = yes ] || { echo "aborted"; exit 1; }
gunzip -c "$1" | docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T postgres \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
echo "Restored $1"
