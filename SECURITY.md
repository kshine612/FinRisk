# Security notes

What the app does, what it leaves to you, and the known limits. Review before putting it on a
public network.

## Built in

- **Passwords:** Argon2id hashes; 8 to 128 characters (the cap stops oversized-input abuse of the
  hash). Unknown-user logins still run a hash so timing does not reveal which emails exist.
- **Tokens:** signed JWTs (HS256/384/512 only, never `none`) that must carry `sub` and `exp`;
  they expire after `ACCESS_TOKEN_EXPIRE_MINUTES` and are re-checked against the user record on
  every request, so a deactivated account stops working at once.
- **Secrets:** the app refuses to start outside `APP_ENV=development` with a placeholder, empty
  or short (< 32 characters) `JWT_SECRET_KEY`. `.env` is git-ignored.
- **Login throttling:** repeated failures for the same address and email are blocked for a
  window. `RATE_LIMIT_BACKEND=redis` shares the count across workers and falls back to a
  per-process count if Redis is down.
- **Administrators:** background job history (`/jobs`, including which symbols failed to ingest)
  is limited to administrators. The flag lives on the user record and is checked on every request,
  so revoking it takes effect immediately. Nobody becomes an admin through the API: grant it from
  the server with `uv run python -m app.cli make-admin you@example.com` (and `revoke-admin`).
- **Ownership:** every portfolio query is scoped to the signed-in user; other users get 404, not
  403, so ids cannot be probed. Tests cover reads, writes and every analytics endpoint.
- **Headers:** the API sends `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Cache-Control: no-store` and a deny-all CSP. The web image (nginx) sends a CSP that allows
  only its own scripts, plus the same framing and sniffing protections, on every static response
  (checked in CI).
- **Docs:** `/docs`, `/redoc` and `/openapi.json` are off outside development unless
  `DOCS_ENABLED=true`.
- **CORS:** closed unless `CORS_ORIGINS` lists exact origins; no credentials, no wildcard.
- **Metrics:** `/metrics` is off by default; set `METRICS_TOKEN` if you enable it.
- **Containers:** both images run as non-root; the backend image holds production dependencies
  only (checked in CI).
- **Dependencies:** `npm audit` reports no known vulnerabilities (react-router was upgraded to
  v7 for that reason). Run `uv run pip-audit` (or your scanner of choice) on the backend before
  each release.

## Up to you in production

- **HTTPS:** terminate TLS in front of the web container (load balancer or reverse proxy). Do
  not serve the app over plain HTTP; tokens travel in a header.
- **Client addresses:** behind a proxy, uvicorn only trusts `X-Forwarded-For` from addresses in
  `FORWARDED_ALLOW_IPS`. Until you set it to your proxy's address, login throttling sees the
  proxy as the client, which still limits each email but not each source.
- **Secrets:** generate `JWT_SECRET_KEY` with `openssl rand -hex 32`, keep it and the database
  password in your platform's secret store, and rotate them if they leak (rotating the JWT key
  signs everyone out).
- **Database:** use a dedicated database user with only the rights the app needs, and back it up.

## Known limits

- **Open registration:** anyone who can reach the API can create an account, and the register
  endpoint says when an email is already taken. Put sign-up behind an invite or a network
  boundary if that matters to you.
- **Token storage:** the web app keeps the token in `sessionStorage`, so a cross-site-scripting
  bug would expose it. The CSP is the main defence; there are no refresh tokens or server-side
  revocation, so a stolen token works until it expires.
- **Account lockout:** the failure limit can be used to lock a known email out for one window.
- **Demo data:** all market data is synthetic; nothing here is investment advice.

## Reporting

Open a private security advisory on the GitHub repository rather than a public issue.

## Production deployment

`docker-compose.prod.yml` publishes only the Caddy proxy (HTTPS, HSTS), keeps Postgres/Redis on internal networks, requires every secret to be set (Redis is password protected), runs containers non-root with read-only filesystems where possible, and disables API docs. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
