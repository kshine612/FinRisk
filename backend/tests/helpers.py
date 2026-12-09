import os
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

from alembic.config import Config
from fastapi.testclient import TestClient

from app.modules.market_data.interfaces import (
    AssetRef,
    FxRatePoint,
    Interval,
    ProviderError,
    RawBar,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "correct-horse-battery"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
IS_POSTGRES = bool(TEST_DATABASE_URL and TEST_DATABASE_URL.startswith("postgresql"))
API = "/api/v1"


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def make_bar(day: date, close: str = "100", **overrides: object) -> RawBar:
    price = Decimal(close)
    values: dict[str, object] = {
        "trade_date": day,
        "open": price,
        "high": price + Decimal("2"),
        "low": price - Decimal("2"),
        "close": price,
        "adjusted_close": price,
        "volume": Decimal("1000"),
    }
    values.update(overrides)
    return RawBar(**values)  # type: ignore[arg-type]


class FakeProvider:
    """Scriptable provider. Named "demo" so it matches the seeded provider mappings."""

    name = "demo"

    def __init__(
        self,
        bars: Sequence[RawBar] = (),
        *,
        fail_times: int = 0,
        error: type[ProviderError] | None = None,
        fail_symbols: Sequence[str] = (),
    ) -> None:
        self.bars = list(bars)
        self.fail_times = fail_times
        self.error = error
        self.fail_symbols = set(fail_symbols)
        self.calls = 0

    def supports(self, asset: AssetRef) -> bool:
        return True

    def fetch_bars(
        self, asset: AssetRef, interval: Interval, start: date, end: date
    ) -> list[RawBar]:
        self.calls += 1
        if self.error is not None and (
            self.calls <= self.fail_times or asset.provider_symbol in self.fail_symbols
        ):
            raise self.error("scripted failure")
        return [bar for bar in self.bars if start <= bar.trade_date <= end]


class FakeFxProvider:
    """Scriptable FX provider. Named "demo" so it matches the seeded data source."""

    name = "demo"

    def __init__(
        self,
        points: Sequence[FxRatePoint] = (),
        *,
        fail_times: int = 0,
        error: type[ProviderError] | None = None,
    ) -> None:
        self.points = list(points)
        self.fail_times = fail_times
        self.error = error
        self.calls = 0

    def fetch_rates(self, base: str, quote: str, start: date, end: date) -> list[FxRatePoint]:
        self.calls += 1
        if self.error is not None and self.calls <= self.fail_times:
            raise self.error("scripted failure")
        return [p for p in self.points if start <= p.rate_date <= end]


def find_asset_id(client: "TestClient", headers: dict[str, str], symbol: str) -> str:
    assets = client.get(f"{API}/assets", headers=headers).json()
    return next(a["id"] for a in assets if a["symbol"] == symbol)
