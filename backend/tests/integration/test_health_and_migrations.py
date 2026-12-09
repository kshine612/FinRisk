from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app
from tests.helpers import API, IS_POSTGRES, TEST_DATABASE_URL, alembic_config

APP_TABLES = {
    "users",
    "assets",
    "data_sources",
    "asset_provider_mappings",
    "price_bars",
    "fx_rates",
    "portfolios",
    "transactions",
}


def test_liveness_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


@pytest.mark.skipif(IS_POSTGRES, reason="PostgreSQL test schema is built by Alembic")
def test_readiness_reports_pending_migrations(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "migrations_pending"


@pytest.mark.skipif(not IS_POSTGRES, reason="needs the Alembic-built PostgreSQL schema")
def test_readiness_is_green_when_migrations_are_applied(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["migration_revision"] == body["migration_head"]


def test_readiness_reports_an_unreachable_database(settings: Settings, tmp_path: Path) -> None:
    broken: Engine = create_engine(f"sqlite:///{tmp_path}/missing-dir/db.sqlite3")
    factory = sessionmaker(bind=broken)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app: FastAPI = create_app(settings)
    app.dependency_overrides[get_db] = override
    response = TestClient(app).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "database_unreachable"


def test_unknown_routes_and_methods_use_the_error_envelope(client: TestClient) -> None:
    missing = client.get("/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    wrong_method = client.delete(f"{API}/auth/me")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"


def test_unexpected_errors_return_a_generic_500(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internals")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret internals" not in response.text


def test_migrations_run_forwards_and_backwards_on_sqlite(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path}/migrate.sqlite3"
    config = alembic_config(url)
    command.upgrade(config, "head")
    assert set(inspect(create_engine(url)).get_table_names()) >= APP_TABLES
    command.downgrade(config, "base")
    assert not APP_TABLES & set(inspect(create_engine(url)).get_table_names())


@pytest.mark.skipif(not IS_POSTGRES, reason="needs PostgreSQL")
def test_postgres_migrations_round_trip_and_match_the_models(engine: Engine) -> None:
    assert TEST_DATABASE_URL is not None
    config = alembic_config(TEST_DATABASE_URL)
    command.downgrade(config, "base")
    assert not APP_TABLES & set(inspect(engine).get_table_names())
    command.upgrade(config, "head")
    with engine.connect() as connection:
        drift = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert drift == []
