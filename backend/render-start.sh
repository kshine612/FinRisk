#!/bin/sh
# Start-up for single-service hosts (Render): migrate, seed, load synthetic prices, then serve.
set -e
alembic upgrade head
python -m app.cli seed
python -m app.cli ingest || echo "ingest failed; continuing with existing data"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
