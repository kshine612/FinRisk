# Deploy on Render

1. Push the repo to GitHub (done) and sign in at render.com.
2. **New + → Blueprint**, choose `kshine612/FinRisk`, and apply `render.yaml`. It creates the
   Postgres database, the API (`finrisk-api`, JWT secret generated automatically) and the web app
   (`finrisk-web`). No manual environment variables are needed.
3. Open the `finrisk-web` URL once both are live (the API's first start loads the demo data).
4. Register in the UI. For admin access (Jobs page), open the API service's **Shell** and run
   `python -m app.cli make-admin you@example.com` (Shell needs a paid instance; otherwise skip).

**API address:** the web app calls the API directly. `render.yaml` sets `VITE_API_URL` on the web
service (build time) and `CORS_ORIGINS` on the API; both contain the service URLs
(`finrisk-api-m68s.onrender.com`, `finrisk-web.onrender.com`). If Render gave your services other
URLs, change those two values and redeploy the web service (a rebuild is needed because
`VITE_API_URL` is baked into the build).

Free-plan notes: the API sleeps after inactivity (first request takes ~1 minute) and the free
Postgres database expires after 30 days; use a paid database for anything long-lived. Data is
synthetic, and the daily refresh job is not scheduled.
