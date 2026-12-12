#!/usr/bin/env bash
# Dump the production database to a timestamped, compressed file.
#   scripts/backup.sh [output-dir]      (default: ./backups, kept out of git)
# Restore with: scripts/restore.sh <file>
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-backups}"
mkdir -p "$OUT"
FILE="$OUT/finrisk-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
umask 077
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  | gzip > "$FILE"
echo "Wrote $FILE"
