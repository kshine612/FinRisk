from collections.abc import Iterator
from datetime import date

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401  (registers all tables on Base.metadata)
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.seed import seed_reference_data
from app.database.session import get_db
from app.main import create_app
from app.modules.auth import dependencies as auth_dependencies
from app.modules.auth import service as auth_service
from app.modules.market_data.providers.registry import build_fx_providers, build_providers
from app.modules.market_data.services.fx_ingestion import FxIngestionService
from app.modules.market_data.services.ingestion import IngestionService
from tests.helpers import (
    API,
    IS_POSTGRES,
    TEST_DATABASE_URL,
    TEST_PASSWORD,
    alembic_config,
    create_portfolio,
    trade,
)


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    if IS_POSTGRES:
        assert TEST_DATABASE_URL is not None
        eng = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
        if "test" not in (eng.url.database or ""):
            raise RuntimeError("TEST_DATABASE_URL must point at a database with 'test' in its name")
        with eng.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        command.upgrade(alembic_config(TEST_DATABASE_URL), "head")
    else:
        path = tmp_path_factory.mktemp("sqlite") / "test.sqlite3"
        eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

        @event.listens_for(eng, "connect")
        def _enable_foreign_keys(dbapi_connection, _record):  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_tables(engine: Engine) -> Iterator[None]:
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def settings(engine: Engine) -> Settings:
    return Settings(
        DATABASE_URL=engine.url.render_as_string(hide_password=False),
        JWT_SECRET_KEY="test-secret-key-that-is-long-enough-for-hs256",
        LOGIN_RATE_LIMIT_ATTEMPTS=3,
        LOGIN_RATE_LIMIT_WINDOW_SECONDS=60,
        DEBUG=False,
    )  # type: ignore[call-arg]


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session


@pytest.fixture
def client(engine: Engine, settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    auth_dependencies._login_limiter = None  # fresh failure counts for every test
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    email = "kj@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": TEST_PASSWORD})
    response = client.post(f"{API}/auth/login", data={"username": email, "password": TEST_PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(client: TestClient, db: Session) -> dict[str, str]:
    email = "admin@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": TEST_PASSWORD})
    assert auth_service.set_admin(db, email, True) is not None
    response = client.post(f"{API}/auth/login", data={"username": email, "password": TEST_PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def seeded(db: Session) -> Session:
    seed_reference_data(db)
    return db


@pytest.fixture
def ingested(seeded: Session) -> Session:
    """Seeded assets with synthetic daily bars for early 2024."""
    service = IngestionService(seeded, build_providers())
    _, failures = service.ingest_all(date(2024, 1, 1), date(2024, 3, 29))
    assert failures == {}
    return seeded


@pytest.fixture
def long_history(seeded: Session) -> Session:
    """Three years of synthetic bars for every asset, plus USDINR, enough for risk metrics."""
    start, end = date(2022, 1, 3), date(2024, 12, 31)
    _, failures = IngestionService(seeded, build_providers()).ingest_all(start, end)
    assert failures == {}
    FxIngestionService(seeded, build_fx_providers()).ingest_pair("demo", "USD", "INR", start, end)
    return seeded


@pytest.fixture
def holdings(client: TestClient, auth_headers: dict[str, str], long_history: Session) -> str:
    """A portfolio in INR holding one Indian equity, one US equity and spot gold."""
    pid = create_portfolio(client, auth_headers)
    for symbol, quantity, price in [
        ("RELIANCE", "50", "2500"),
        ("AAPL", "10", "180"),
        ("XAUUSD", "2", "2000"),
    ]:
        assert (
            trade(client, auth_headers, pid, symbol, quantity=quantity, price=price).status_code
            == 201
        )
    return pid
