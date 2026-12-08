"""Idempotent reference data: the demo data source and assets across the four instrument groups.

Symbols are illustrative. Confirm each one against the chosen vendor before using real data.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import (
    Asset,
    AssetClass,
    AssetProviderMapping,
    DataSource,
    InstrumentType,
    PriceUnit,
)

DEMO_SOURCE_NAME = "demo"


@dataclass(frozen=True)
class AssetSeed:
    symbol: str
    name: str
    asset_class: AssetClass
    instrument_type: InstrumentType
    exchange: str
    country: str
    currency: str
    price_unit: PriceUnit
    timezone: str
    note: str | None = None


ASSET_SEEDS = [
    # Indian equities
    AssetSeed("RELIANCE", "Reliance Industries", AssetClass.EQUITY, InstrumentType.STOCK,
              "NSE", "IN", "INR", PriceUnit.SHARE, "Asia/Kolkata"),
    AssetSeed("TCS", "Tata Consultancy Services", AssetClass.EQUITY, InstrumentType.STOCK,
              "NSE", "IN", "INR", PriceUnit.SHARE, "Asia/Kolkata"),
    # US equities
    AssetSeed("AAPL", "Apple Inc.", AssetClass.EQUITY, InstrumentType.STOCK,
              "NASDAQ", "US", "USD", PriceUnit.SHARE, "America/New_York"),
    AssetSeed("MSFT", "Microsoft Corporation", AssetClass.EQUITY, InstrumentType.STOCK,
              "NASDAQ", "US", "USD", PriceUnit.SHARE, "America/New_York"),
    # Indian gold: an NSE-listed gold ETF trades like an equity and gives clean daily bars
    AssetSeed("GOLDBEES", "Gold ETF (India)", AssetClass.GOLD, InstrumentType.ETF,
              "NSE", "IN", "INR", PriceUnit.UNIT, "Asia/Kolkata",
              note="Illustrative ETF choice; confirm the symbol with the vendor"),
    # International gold: OTC spot, USD per troy ounce, no volume
    AssetSeed("XAUUSD", "Gold spot (USD per troy ounce)", AssetClass.GOLD, InstrumentType.SPOT,
              "GLOBAL", "GLOBAL", "USD", PriceUnit.TROY_OUNCE, "UTC",
              note="OTC spot; daily close convention to be fixed per vendor"),
]  # fmt: skip


def seed_reference_data(db: Session) -> None:
    source = db.scalar(select(DataSource).where(DataSource.name == DEMO_SOURCE_NAME))
    if source is None:
        source = DataSource(
            name=DEMO_SOURCE_NAME,
            provider_type="synthetic",
            is_synthetic=True,
            license_notes="Generated locally; not market data.",
        )
        db.add(source)
        db.flush()

    for seed in ASSET_SEEDS:
        asset = db.scalar(
            select(Asset).where(
                Asset.exchange == seed.exchange,
                Asset.symbol == seed.symbol,
                Asset.instrument_type == seed.instrument_type.value,
            )
        )
        if asset is None:
            asset = Asset(
                symbol=seed.symbol,
                name=seed.name,
                asset_class=seed.asset_class.value,
                instrument_type=seed.instrument_type.value,
                exchange=seed.exchange,
                country=seed.country,
                currency=seed.currency,
                price_unit=seed.price_unit.value,
                timezone=seed.timezone,
                extra_metadata={"note": seed.note} if seed.note else {},
            )
            db.add(asset)
            db.flush()

        has_mapping = db.scalar(
            select(AssetProviderMapping.id).where(
                AssetProviderMapping.asset_id == asset.id,
                AssetProviderMapping.source_id == source.id,
            )
        )
        if has_mapping is None:
            db.add(
                AssetProviderMapping(
                    asset_id=asset.id, source_id=source.id, provider_symbol=seed.symbol
                )
            )
    db.commit()
