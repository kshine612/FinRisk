#!/usr/bin/env bash
# Single-container start for Replit: SQLite + API on 127.0.0.1:8000 + built web app on port 5000.
# Requires the Replit Secret JWT_SECRET_KEY (32+ characters). See docs/REPLIT.md.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${JWT_SECRET_KEY:?Add JWT_SECRET_KEY in Replit Secrets (openssl rand -hex 32)}"

export APP_ENV=production DEBUG=false DOCS_ENABLED=false
export DATABASE_URL="${DATABASE_URL:-sqlite:///$PWD/backend/finrisk.sqlite3}"
export MARKET_DATA_PROVIDER=demo RATE_LIMIT_BACKEND=memory FORWARDED_ALLOW_IPS='*'
unset UV_NATIVE_TLS

command -v uv >/dev/null || pip install --quiet --user uv
export PATH="$HOME/.local/bin:$PATH"

( cd backend
  uv sync --frozen --no-dev
  uv run alembic upgrade head
  uv run python -m app.cli seed
  # Synthetic prices; safe to repeat.
  uv run python -m app.cli ingest )

( cd frontend
  [ -d node_modules ] || npm ci
  [ -d dist ] || npm run build )

( cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers ) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
cd frontend && exec npx vite preview
