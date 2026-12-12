# Deployment

`docker-compose.prod.yml` runs the whole platform behind automatic HTTPS on one Linux host with
Docker Compose v2.

```
internet ─► caddy :80/:443 ─► web (nginx, static UI + /api proxy) ─► api ─► postgres, redis
                                                          worker, beat ─┘
```

Only Caddy publishes ports. Postgres, Redis, worker and beat sit on a network with no route out.
The platform uses synthetic data only (`MARKET_DATA_PROVIDER=demo`).

## First deployment

1. Point a DNS `A`/`AAAA` record for your domain at the host and open ports 80 and 443.
2. Create the settings file and fill in every value:
   ```bash
   cp .env.prod.example .env.prod
   chmod 600 .env.prod
   openssl rand -hex 32     # run three times: POSTGRES_PASSWORD, REDIS_PASSWORD, JWT_SECRET_KEY
   ```
   Set `SITE_ADDRESS` to your domain and `ACME_EMAIL` to a real address. Compose refuses to start
   while a required secret is missing, and the API refuses a short or placeholder JWT secret.
3. Start it:
   ```bash
   docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
   docker compose --env-file .env.prod -f docker-compose.prod.yml ps
   ```
   The `migrate` service applies migrations and seeds the asset catalogue, then exits.
4. Register in the UI, then make yourself an administrator (needed for the Jobs page):
   ```bash
   docker compose --env-file .env.prod -f docker-compose.prod.yml exec api \
     python -m app.cli make-admin you@example.com
   ```

If another proxy already terminates TLS, set `SITE_ADDRESS=:80` and forward to the host's port 80.

## Updating

```bash
git pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
```

Migrations run automatically before the new API and workers start.

## Backups

```bash
scripts/backup.sh            # writes backups/finrisk-<UTC timestamp>.sql.gz (mode 600)
scripts/restore.sh backups/finrisk-20260101T000000Z.sql.gz     # asks for confirmation
```

Schedule the backup with cron, copy the files off the host, and **test a restore** on a spare
machine before you rely on it. Example crontab line (daily 02:00):
`0 2 * * * cd /opt/FinRisk && scripts/backup.sh >> /var/log/finrisk-backup.log 2>&1`

## Hardening notes

- Containers run as non-root with `no-new-privileges`; API, worker and beat have read-only root
  filesystems. Logs rotate at 5 x 10 MB.
- Docs (`/docs`) are disabled and `/metrics` is not reachable through the proxy. To scrape metrics,
  set `METRICS_ENABLED=true` plus a `METRICS_TOKEN` and reach the API from inside the Docker network.
- Login throttling is shared between API workers through Redis and uses the real client address,
  taken from `X-Forwarded-For` (`FORWARDED_ALLOW_IPS=*` is safe only because the API is not
  published; do not publish its port).
- Rotating `JWT_SECRET_KEY` signs every user out. Changing `POSTGRES_PASSWORD` in `.env.prod` does not
  change an existing database; alter the role inside Postgres first.
- Keep the host patched, use a firewall that allows only 22/80/443, and update the base images
  periodically (`up -d --build --pull always`).
