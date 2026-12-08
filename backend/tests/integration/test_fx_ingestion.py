from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from tenacity.wait import wait_none

from app.core.exceptions import NotFoundError
from app.modules.market_data.interfaces import FxRatePoint, ProviderUnavailableError
from app.modules.market_data.models import DataSource, FxRate
from app.modules.market_data.providers.registry import build_fx_providers
from app.modules.market_data.services.fx_ingestion import FxIngestionService
from app.modules.market_data.services.queries import MarketDataService
from tests.helpers import FakeFxProvider

START, END = date(2024, 1, 1), date(2024, 1, 31)
WEEKDAYS = [date(2024, 1, d) for d in range(1, 32) if date(2024, 1, d).weekday() < 5]


def service(db: Session, provider: FakeFxProvider, **kwargs: object) -> FxIngestionService:
    return FxIngestionService(db, {"demo": provider}, retry_wait=wait_none(), **kwargs)  # type: ignore[arg-type]


def point(day: date, rate: str = "83.25") -> FxRatePoint:
    return FxRatePoint(day, Decimal(rate))


def test_demo_rates_are_stored_and_reruns_write_nothing(seeded: Session) -> None:
    fx = FxIngestionService(seeded, build_fx_providers())
    first = fx.ingest_pair("demo", "USD", "INR", START, END)
    assert (first.pair, first.fetched, first.written) == ("USDINR", len(WEEKDAYS), len(WEEKDAYS))
    assert fx.ingest_pair("demo", "USD", "INR", START, END).written == 0
    assert seeded.scalar(select(func.count()).select_from(FxRate)) == len(WEEKDAYS)


def test_rates_are_readable_in_date_order_through_the_service(seeded: Session) -> None:
    FxIngestionService(seeded, build_fx_providers()).ingest_pair("demo", "USD", "INR", START, END)
    rates = MarketDataService(seeded).get_fx_rates("USD", "INR", start=date(2024, 1, 10))
    assert [r.rate_date for r in rates] == [d for d in WEEKDAYS if d >= date(2024, 1, 10)]
    assert MarketDataService(seeded).get_fx_rates("INR", "USD") == []  # only the stored direction


def test_a_changed_rate_is_updated_and_restamped(seeded: Session) -> None:
    t1 = datetime(2024, 2, 1, 9, 0, tzinfo=UTC)
    service(seeded, FakeFxProvider([point(WEEKDAYS[0], "83.00")]), clock=lambda: t1).ingest_pair(
        "demo", "USD", "INR", START, END
    )
    result = service(
        seeded, FakeFxProvider([point(WEEKDAYS[0], "84.50")]), clock=lambda: t1 + timedelta(days=1)
    ).ingest_pair("demo", "USD", "INR", START, END)
    assert result.written == 1
    seeded.expire_all()
    assert seeded.scalars(select(FxRate)).one().rate == Decimal("84.5")


def test_invalid_rates_are_rejected(seeded: Session) -> None:
    provider = FakeFxProvider(
        [point(WEEKDAYS[0]), point(WEEKDAYS[1], "0"), point(date(2999, 1, 1))]
    )
    result = service(seeded, provider).ingest_pair("demo", "USD", "INR", START, date(2999, 12, 31))
    assert result.written == 1
    assert sorted(result.rejected) == [WEEKDAYS[1], date(2999, 1, 1)]


def test_transient_errors_are_retried(seeded: Session) -> None:
    provider = FakeFxProvider([point(WEEKDAYS[0])], fail_times=2, error=ProviderUnavailableError)
    assert service(seeded, provider).ingest_pair("demo", "USD", "INR", START, END).written == 1
    assert provider.calls == 3


def test_unknown_data_source_is_an_error(seeded: Session) -> None:
    with pytest.raises(NotFoundError) as caught:
        FxIngestionService(seeded, build_fx_providers()).ingest_pair(
            "nonexistent", "USD", "INR", START, END
        )
    assert caught.value.code == "unknown_data_source"


def test_data_source_row_is_required(db: Session) -> None:
    # Providers exist in code but nothing was seeded into the database.
    with pytest.raises(NotFoundError):
        FxIngestionService(db, build_fx_providers()).ingest_pair("demo", "USD", "INR", START, END)


def test_database_rejects_a_pair_with_the_same_currency(seeded: Session) -> None:
    source_id = seeded.scalars(select(DataSource.id)).first()
    seeded.add(
        FxRate(
            base_currency="USD", quote_currency="USD", rate_date=START,
            rate=Decimal("1"), source_id=source_id,
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError):
        seeded.commit()
    seeded.rollback()
