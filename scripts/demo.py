"""Run FinRisk locally with demo data: one command, no Docker, no database to install.

    python scripts/demo.py

Needs Python 3.10+, uv (https://docs.astral.sh/uv/) and Node.js 20+. It uses a SQLite file
(backend/demo.sqlite3), loads synthetic prices, creates a demo account with a sample portfolio and
starts the API (port 8000) and the web app (port 5173). Press Ctrl+C to stop.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
API = "http://127.0.0.1:8000"
WEB = "http://localhost:5173"
EMAIL, PASSWORD = "demo@example.com", "demo-password-123"
WINDOWS = os.name == "nt"

ENV = {
    **os.environ,
    "APP_ENV": "development",
    "DATABASE_URL": f"sqlite:///{(BACKEND / 'demo.sqlite3').as_posix()}",
    "JWT_SECRET_KEY": "demo-only-secret-key-not-for-real-use-0123456789",
    "LOGIN_RATE_LIMIT_ATTEMPTS": "50",
}
for name in ("UV_NATIVE_TLS",):
    ENV.pop(name, None)


def need(program: str, hint: str) -> None:
    if shutil.which(program) is None:
        sys.exit(f"'{program}' was not found. {hint}")


def run(command: list[str], cwd: Path, label: str) -> None:
    print(f"- {label}...", flush=True)
    result = subprocess.run(command, cwd=cwd, env=ENV, shell=WINDOWS)
    if result.returncode != 0:
        sys.exit(f"Step failed: {label}")


def call(method: str, path: str, body: object = None, token: str | None = None, form: bool = False):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = None
    if body is not None and form:
        from urllib.parse import urlencode

        data = urlencode(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


def wait_for_api() -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(API + "/health", timeout=2)
            return
        except OSError:
            time.sleep(1)
    sys.exit("The API did not start. Check the messages above.")


def create_sample_data() -> None:
    print("- creating the demo account and a sample portfolio...", flush=True)
    call("POST", "/api/v1/auth/register", {"email": EMAIL, "password": PASSWORD})
    run(["uv", "run", "python", "-m", "app.cli", "make-admin", EMAIL], BACKEND, "making the demo user an admin")
    _, login = call("POST", "/api/v1/auth/login", {"username": EMAIL, "password": PASSWORD}, form=True)
    token = login["access_token"]
    _, existing = call("GET", "/api/v1/portfolios", token=token)
    if any(p["name"] == "Demo portfolio" for p in existing):
        return
    _, portfolio = call(
        "POST", "/api/v1/portfolios", {"name": "Demo portfolio", "base_currency": "INR"}, token
    )
    _, assets = call("GET", "/api/v1/assets", token=token)
    by_symbol = {a["symbol"]: a["id"] for a in assets}
    for symbol, quantity, price in [
        ("RELIANCE", "40", "2400"),
        ("TCS", "15", "3500"),
        ("AAPL", "12", "180"),
        ("XAUUSD", "3", "2000"),
    ]:
        call(
            "POST",
            f"/api/v1/portfolios/{portfolio['id']}/transactions",
            {"asset_id": by_symbol[symbol], "side": "BUY", "trade_date": "2025-01-02",
             "quantity": quantity, "price": price},
            token,
        )


def main() -> None:
    need("uv", "Install it from https://docs.astral.sh/uv/ and run this again.")
    need("npm", "Install Node.js 20 or newer from https://nodejs.org and run this again.")

    print("Setting up FinRisk (the first run takes a few minutes)")
    run(["uv", "sync"], BACKEND, "installing backend packages")
    run(["uv", "run", "alembic", "upgrade", "head"], BACKEND, "creating the database")
    run(["uv", "run", "python", "-m", "app.cli", "seed"], BACKEND, "loading assets")
    run(["uv", "run", "python", "-m", "app.cli", "ingest"], BACKEND, "generating demo prices")
    if not (FRONTEND / "node_modules").exists():
        run(["npm", "install"], FRONTEND, "installing web app packages")

    api = subprocess.Popen(
        ["uv", "run", "uvicorn", "app.main:app", "--port", "8000"],
        cwd=BACKEND, env=ENV, shell=WINDOWS,
    )
    web = subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", "5173", "--strictPort", "--host", "127.0.0.1"],
        cwd=FRONTEND, env=ENV, shell=WINDOWS,
    )
    try:
        wait_for_api()
        create_sample_data()
        print(f"\nFinRisk is running.\n  Open:     {WEB}\n  Sign in:  {EMAIL}  /  {PASSWORD}"
              f"\n  API docs: {API}/docs\nPress Ctrl+C to stop.\n", flush=True)
        api.wait()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for process in (web, api):
            process.terminate()


if __name__ == "__main__":
    main()
