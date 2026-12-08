from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tenacity.wait import wait_none

from app.core.exceptions import NotFoundError
from app.database.seed import ASSET_SEEDS, seed_reference_data
from app.modules.market_data.interfaces import ProviderDataError, ProviderUnavailableError
from app.modules.market_data.models import Asset, AssetProviderMapping, PriceBar
from app.modules.market_data.providers.registry import build_providers
from app.modules.market_data.services.ingestion import IngestionService
from tests.helpers import FakeProvider, make_bar

START, END = date(2024, 1, 1), date(2024, 1, 31)
WEEKDAYS = [date(2024, 1, d) for d in range(1, 32) if date(2024, 1, d).weekday() < 5]


def asset(db: Session, symbol: str = "RELIANCE") -> Asset:
    return db.scalars(select(Asset).where(Asset.symbol == symbol)).one()


def service(db: Session, provider: FakeProvider, **kwargs: object) -> IngestionService:
    return IngestionService(db, {"demo": provider}, retry_wait=wait_none(), **kwargs)  # type: ignore[arg-type]


def naive(moment: datetime) -> datetime:
    """UTC wall time. SQLite returns naive UTC; PostgreSQL returns the session time zone."""
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(UTC).replace(tzinfo=None)


def test_seed_is_idempotent_and_covers_all_four_groups(db: Session) -> None:
    seed_reference_data(db)
    seed_reference_data(db)
    assert db.scalar(select(func.count()).select_from(Asset)) == len(ASSET_SEEDS)
    assert db.scalar(select(func.count()).select_from(AssetProviderMapping)) == len(ASSET_SEEDS)
    groups = {(a.country, a.asset_class) for a in db.scalars(select(Asset))}
    assert groups == {("IN", "EQUITY"), ("US", "EQUITY"), ("IN", "GOLD"), ("GLOBAL", "GOLD")}


def test_ingest_stores_bars_and_reruns_write_nothing(seeded: Session) -> None:
    bars = [make_bar(day, "100") for day in WEEKDAYS]
    first = service(seeded, FakeProvider(bars)).ingest_asset(asset(seeded), START, END)
    assert (first.fetched, first.written, first.rejected) == (len(bars), len(bars), [])

    stamps = set(seeded.scalars(select(PriceBar.ingested_at)))
    second = service(seeded, FakeProvider(bars)).ingest_asset(asset(seeded), START, END)
    assert second.written == 0
    assert set(seeded.scalars(select(PriceBar.ingested_at))) == stamps
    assert seeded.scalar(select(func.count()).select_from(PriceBar)) == len(bars)


def test_changed_values_are_updated_and_restamped(seeded: Session) -> None:
    t1 = datetime(2024, 2, 1, 9, 0, tzinfo=UTC)
    t2 = t1 + timedelta(days=1)
    day = WEEKDAYS[0]
    service(seeded, FakeProvider([make_bar(day, "100")]), clock=lambda: t1).ingest_asset(
        asset(seeded), START, END
    )
    result = service(seeded, FakeProvider([make_bar(day, "105")]), clock=lambda: t2).ingest_asset(
        asset(seeded), START, END
    )
    assert result.written == 1
    seeded.expire_all()
    stored = seeded.scalars(select(PriceBar)).one()
    assert stored.close == Decimal("105")
    assert naive(stored.ingested_at) == naive(t2)


def test_invalid_bars_are_rejected_not_stored(seeded: Session) -> None:
    good = make_bar(WEEKDAYS[0])
    bad_high = make_bar(WEEKDAYS[1], high=Decimal("50"))  # high below open and close
    bad_price = make_bar(WEEKDAYS[2], open=Decimal("0"))
    future = make_bar(date(2999, 1, 1))
    result = service(seeded, FakeProvider([good, bad_high, bad_price, future])).ingest_asset(
        asset(seeded), START, date(2999, 12, 31)
    )
    assert result.written == 1
    assert {r.reason for r in result.rejected} == {
        "high is below open or close",
        "prices must be positive",
        "trade_date is in the future",
    }
    assert seeded.scalar(select(func.count()).select_from(PriceBar)) == 1


def test_transient_provider_errors_are_retried(seeded: Session) -> None:
    provider = FakeProvider([make_bar(WEEKDAYS[0])], fail_times=2, error=ProviderUnavailableError)
    result = service(seeded, provider).ingest_asset(asset(seeded), START, END)
    assert provider.calls == 3
    assert result.written == 1


def test_retries_are_bounded(seeded: Session) -> None:
    provider = FakeProvider([make_bar(WEEKDAYS[0])], fail_times=99, error=ProviderUnavailableError)
    with pytest.raises(ProviderUnavailableError):
        service(seeded, provider).ingest_asset(asset(seeded), START, END)
    assert provider.calls == 3


def test_data_errors_are_not_retried(seeded: Session) -> None:
    provider = FakeProvider(fail_times=99, error=ProviderDataError)
    with pytest.raises(ProviderDataError):
        service(seeded, provider).ingest_asset(asset(seeded), START, END)
    assert provider.calls == 1


def test_asset_without_a_provider_mapping_is_an_error(seeded: Session) -> None:
    orphan = Asset(
        symbol="ORPHAN", name="No mapping", asset_class="EQUITY", instrument_type="STOCK",
        exchange="NSE", country="IN", currency="INR", price_unit="SHARE", timezone="Asia/Kolkata",
    )  # fmt: skip
    seeded.add(orphan)
    seeded.commit()
    with pytest.raises(NotFoundError) as caught:
        service(seeded, FakeProvider()).ingest_asset(orphan, START, END)
    assert caught.value.code == "no_provider_mapping"


def test_unknown_provider_name_is_skipped(seeded: Session) -> None:
    with pytest.raises(NotFoundError):
        IngestionService(seeded, {}).ingest_asset(asset(seeded), START, END)


def test_ingest_all_isolates_one_failing_asset(seeded: Session) -> None:
    provider = FakeProvider([make_bar(WEEKDAYS[0])], error=ProviderDataError, fail_symbols=["TCS"])
    results, failures = service(seeded, provider).ingest_all(START, END)
    assert set(failures) == {"TCS"}
    assert len(results) == len(ASSET_SEEDS) - 1


def test_demo_provider_ingests_every_seeded_asset(seeded: Session) -> None:
    results, failures = IngestionService(seeded, build_providers()).ingest_all(START, END)
    assert failures == {}
    assert all(r.written == len(WEEKDAYS) and not r.rejected for r in results)


def test_database_rejects_bars_that_violate_constraints(seeded: Session) -> None:
    from sqlalchemy.exc import IntegrityError

    row = asset(seeded)
    source_id = seeded.scalars(select(AssetProviderMapping.source_id)).first()
    seeded.add(
        PriceBar(
            asset_id=row.id, interval="1d", trade_date=START, open=Decimal("10"),
            high=Decimal("5"), low=Decimal("9"), close=Decimal("10"), source_id=source_id,
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError):
        seeded.commit()
    seeded.rollback()
