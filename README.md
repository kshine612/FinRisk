# FinRisk

Multi-asset financial intelligence and portfolio optimization platform: Indian and US equities,
Indian and international gold. A modular monolith (FastAPI, PostgreSQL, Redis) built backend first.

This is a research and decision-support project, not investment advice.

## Status

The backend, the web app and the background worker are complete. See the [user guide](docs/USER_GUIDE.md) for a tour with screenshots. In place:

- FastAPI app with a JSON error envelope, `/health` and `/health/ready`
- SQLAlchemy 2 + Alembic, with an initial migration (users, assets, provider mappings, price bars)
- Authentication: registration, login (OAuth2 password form), JWT, protected routes, login rate limit
- Asset master with seed data for the four instrument groups
- Market data contracts: provider Protocol, bar validation, synthetic demo provider, idempotent
  daily-bar upsert, price endpoints with cursor pagination
- FX rates (`fx_rates` table, `ingest-fx` command, USDINR demo series)
- Technical indicators: `GET /api/v1/analysis/{asset_id}/indicators` (sma_N, ema_N, rsi_N, atr_N, macd, bollinger)
- Returns: `GET /api/v1/analysis/{asset_id}/returns?period=daily|weekly|monthly`
- Risk metrics: `GET /api/v1/risk/assets/{asset_id}` (volatility, Sharpe, Sortino, max drawdown,
  historical VaR and expected shortfall, optional `base_currency` conversion). It answers 422
  `insufficient_data` below 250 observations rather than guessing.
- Portfolios: `POST/GET/DELETE /api/v1/portfolios`, a buy/sell ledger
  (`/portfolios/{id}/transactions`), and `/portfolios/{id}/positions` with average-cost positions,
  realized and unrealized P&L and base-currency valuation. Overselling is rejected (422
  `insufficient_position`), including backdated sales that would overdraw the ledger.
- Portfolio risk: `GET /portfolios/{id}/risk` (current weights held constant; risk contributions
  and correlations)
- Forecast: `GET /analysis/{asset_id}/forecast?horizon=&drift=zero|historical&lookback=` (price probability cone from EWMA volatility, with a check of how often past cones held the real price)
- Patterns: `GET /analysis/{asset_id}/patterns?days=` (candlesticks, golden/death cross, 60-day breakouts, RSI extremes; descriptive, newest first)
- Outlook score: `GET /analysis/{asset_id}/outlook` (0–100 factor scorecard: momentum, trend, volatility, drawdown, RSI; descriptive, not a forecast)
- Optimization: `GET /portfolios/{id}/optimization?objective=min_variance|max_sharpe|risk_parity&max_weight=`
- Backtest: `GET /portfolios/{id}/backtest?strategies=&lookback=&rebalance_every=&cost_bps=&max_weight=` (walk-forward equal weight, min variance, risk parity, max Sharpe vs current weights, with trading costs)
- Investment recommendation: `GET /advisor/recommendation?amount=&currency=&horizon_years=&risk=conservative|balanced|aggressive` (splits an amount across the assets for three risk styles, ranks single assets, and projects a range of outcomes over 1–10 years; educational, not advice). The web app has a Dashboard and an Invest page for it
- Idea check: `GET /advisor/assessment?asset_ids=&asset_ids=&capital=&horizon_years=&risk=` (per-asset verdict viable/mixed/avoid with reasons, how much of your money to put in so a bad-case loss stays within your comfort level, and a projected range)
- Jobs (administrators only): `GET /jobs`, `GET /jobs/{id}` (history of background runs such as the daily ingestion: status, attempt, result, error)
- Performance: `GET /portfolios/{id}/performance` (value over time, net money invested, time-weighted return)
- Stress test: `POST /portfolios/{id}/stress` (standard and custom equity/gold/FX shocks, worst 1/5/21-day historical windows)
- Monte Carlo: `GET /portfolios/{id}/simulation?horizon=&paths=&method=bootstrap|normal&seed=` (percentile fan, loss probability, drawdown)
  (long-only, in-sample; compares current and target allocation)
- Modules reach each other only through ports (`app/core/ports.py`), wired in `app/api/wiring.py`
- CI (ruff, mypy, import-linter, pytest)
- 366 backend tests (unit and integration), run on SQLite and on PostgreSQL, plus 40 frontend tests

Portfolios are private to their owner. Base-currency cost basis and P&L use the exchange rate on each
trade date (so they include currency moves); asset-currency figures are shown alongside.
All results carry `synthetic_data: true`. FinRisk deliberately runs on synthetic demo data only: there are no vendor adapters or licensing needs.

## Tests

```bash
cd backend
uv run pytest                    # SQLite, no setup needed

# Against PostgreSQL, through the real Alembic migrations. The database name must contain
# "test" because the schema is dropped and recreated.
TEST_DATABASE_URL=postgresql+psycopg://finrisk:finrisk_dev@localhost:5432/finrisk_test uv run pytest

uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run lint-imports
```

## Try the demo locally

No Docker and no database to install. You need [uv](https://docs.astral.sh/uv/), Node.js 20+ and Python 3.10+:

```bash
python scripts/demo.py
```

The first run takes a few minutes. It loads synthetic prices into a SQLite file, creates the account
`demo@example.com` / `demo-password-123` with a sample portfolio, then serves the web app at
http://localhost:5173 (API docs at http://127.0.0.1:8000/docs). Ctrl+C stops it; delete
`backend/demo.sqlite3` to start fresh.

## Quick start

```bash
cp .env.example .env            # then set JWT_SECRET_KEY
docker compose up -d            # PostgreSQL 17 and Redis 7, bound to 127.0.0.1

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.cli seed
uv run python -m app.cli ingest # synthetic demo bars and USDINR, safe to re-run
uv run python -m app.cli ingest-fx --help
uv run uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Register, then use Authorize with your email and password.

### Everything in Docker

```bash
cp .env.example .env            # set JWT_SECRET_KEY to a long random value (the app refuses to start otherwise)
docker compose --profile app up -d --build
docker compose --profile app run --rm migrate python -m app.cli ingest   # one-off history backfill
```

Starts PostgreSQL, Redis, a one-shot `migrate` job (migrations and seed data), the API on
http://127.0.0.1:8000, a Celery worker, one Celery beat scheduler, and the web app on
http://127.0.0.1:8080 (nginx, which proxies `/api` to the API, so no CORS setup is needed).
Without `--profile app`, `docker compose up -d` starts only the databases for local development.
All containers read the same `.env`; inside Docker the database and Redis hosts are set to the
service names automatically. The images are built in CI but have not been run end to end yet.

### Scheduled ingestion

```bash
cd backend
uv run celery -A app.worker.celery_app worker --loglevel=info
uv run celery -A app.worker.celery_app beat --loglevel=info   # run exactly one beat process
```

Weekdays at `INGEST_HOUR_UTC`:`INGEST_MINUTE_UTC` (default 22:00 UTC, after the US close) the worker
refreshes the last `INGEST_LOOKBACK_DAYS` days of prices and USDINR. The overlap picks up corrections
and missed runs, and re-running is safe. A run with failures is retried twice, five minutes apart.
The `ingest` command uses the same job code. Needs Redis (`docker compose up -d`).

### Web app

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api to 127.0.0.1:8000
```

Create an account on the sign-in page, then browse assets (price chart, SMA/RSI, risk), record trades
in a portfolio, and view its positions, risk and suggested allocations. Everything shows a "Demo data"
badge while prices come from the synthetic provider.
Other checks: `npm test`, `npm run lint`, `npm run build`. The dev proxy needs no CORS setup; for a
separately hosted frontend set `CORS_ORIGINS` on the backend.

## Layout

```
backend/app/
  core/        config, security, errors, logging, rate limiting
  api/         router assembly and shared dependencies
  database/    base, session, seed, health checks
  quant/       pure calculation code (no FastAPI or SQLAlchemy imports)
  modules/     auth, users, market_data, ... (talk to each other only via interfaces.py)
frontend/       React + TypeScript web app (Vite)
ml/            experiments and training (later phases)
```

Layering rules are enforced by `import-linter` (see `backend/pyproject.toml`).

## Notes

- The demo provider generates synthetic prices. Its data source is flagged `is_synthetic`.
- Never commit `.env`. Real market data vendors need their licence terms checked first.

Set `RATE_LIMIT_BACKEND=redis` to share the login failure limit across API workers (the compose `app` profile does this). If Redis is down the limiter falls back to a per-process count.

Every response carries an `X-Request-ID` header (a client-supplied safe value is kept), and the same id appears in the request log line. Set `METRICS_ENABLED=true` (optionally with `METRICS_TOKEN`) to expose request counts and latency per route at `/metrics` in Prometheus format; counts are per process.

Latency budgets for the heavy endpoints (risk, optimization, stress, simulation, backtest, performance, analysis) run with the normal suite; `pytest -m performance -s` prints the timings. On three years of daily bars each call takes well under half a second, so no result caching is needed yet.

Administrators get a **Jobs** page (top bar; grant access with `uv run python -m app.cli make-admin EMAIL`) listing recent background runs, such as the daily data ingestion, with status, attempt, duration and result or error.

See [SECURITY.md](SECURITY.md) for what is protected, what to configure for production and the known limits.

To run it on a server with HTTPS, secrets, backups and a hardened container setup, see the [deployment guide](docs/DEPLOYMENT.md).

For a quick single-container deployment on Replit, see [docs/REPLIT.md](docs/REPLIT.md).

To deploy on Render from the repository, see [docs/RENDER.md](docs/RENDER.md) (`render.yaml` Blueprint).
