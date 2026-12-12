# Deploy on Replit (your own account)

This runs the whole app in one Replit container with synthetic data: SQLite, the API, and the
built web app on port 5000. No Docker, Redis or Celery is used (the daily refresh job is not
scheduled; prices are loaded at start-up).

1. In Replit choose **Create App → Import from GitHub** and paste `https://github.com/kshine612/FinRisk`.
2. Open **Secrets** and add `JWT_SECRET_KEY` with a random value of 32+ characters
   (for example the output of `openssl rand -hex 32`, or any long random string).
3. Press **Run**. The first start installs dependencies, migrates the database, loads the demo
   assets and prices and builds the UI (a few minutes). The app then opens in the preview pane.
4. Register an account in the UI. To see the admin-only Jobs page, open the **Shell** and run
   `cd backend && uv run python -m app.cli make-admin you@example.com`.

## Publishing

Use **Deploy → Reserved VM** (the `.replit` file is already set up for it). Autoscale deployments
have no persistent disk, so the SQLite database would reset; for those, attach a Replit Postgres
database and set `DATABASE_URL` as a Secret (use the `postgresql+psycopg://` form).

Notes: anyone with the link can register, and all market data is synthetic.
