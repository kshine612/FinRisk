"""Test environment. Runs before any test module imports the app.

Without TEST_DATABASE_URL the integration tests run on a temporary SQLite file. With it
(PostgreSQL), they run against that database through the real Alembic migrations. The
database name must contain "test", because the schema is dropped and recreated.
"""

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256")
