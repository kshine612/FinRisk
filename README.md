# FinRisk

Multi-asset financial intelligence and portfolio optimization platform: Indian and US equities,
Indian and international gold. A modular monolith (FastAPI, PostgreSQL, Redis) built backend first.

This is a research and decision-support project, not investment advice.

## Status

Phase 1 (backend foundation) scaffold:

- FastAPI app with a JSON error envelope, `/health` and `/health/ready`
- SQLAlchemy 2 + Alembic, with an initial migration (users, assets, provider mappings, price bars)
- Authentication: registration, login (OAuth2 password form), JWT, protected routes, login rate limit
- Asset master with seed data for the four instrument groups
- Market data contracts: provider Protocol, bar validation, synthetic demo provider, idempotent
  daily-bar upsert, price endpoints with cursor pagination
- CI (ruff, mypy, import-linter, pytest)

Still to do in Phase 1: the automated test suite (task 9).

## Quick start

```bash
cp .env.example .env            # then set JWT_SECRET_KEY
docker compose up -d            # PostgreSQL 17 and Redis 7, bound to 127.0.0.1

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.cli seed
uv run python -m app.cli ingest # synthetic demo bars, safe to re-run
uv run uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Register, then use Authorize with your email and password.

## Layout

```
backend/app/
  core/        config, security, errors, logging, rate limiting
  api/         router assembly and shared dependencies
  database/    base, session, seed, health checks
  quant/       pure calculation code (no FastAPI or SQLAlchemy imports)
  modules/     auth, users, market_data, ... (talk to each other only via interfaces.py)
ml/            experiments and training (later phases)
```

Layering rules are enforced by `import-linter` (see `backend/pyproject.toml`).

## Notes

- The demo provider generates synthetic prices. Its data source is flagged `is_synthetic`.
- Never commit `.env`. Real market data vendors need their licence terms checked first.
