import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JSONType


class AssetClass(StrEnum):
    EQUITY = "EQUITY"
    GOLD = "GOLD"


class InstrumentType(StrEnum):
    STOCK = "STOCK"
    ETF = "ETF"
    SPOT = "SPOT"
    FUTURE = "FUTURE"
    BENCHMARK = "BENCHMARK"


class PriceUnit(StrEnum):
    SHARE = "SHARE"
    UNIT = "UNIT"
    TROY_OUNCE = "TROY_OUNCE"
    GRAM = "GRAM"
    TEN_GRAM = "10_GRAM"


def _in_list(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    provider_type: Mapped[str] = mapped_column(String(32))
    # Synthetic data must never be presented as a real market result.
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    license_notes: Mapped[str | None] = mapped_column(Text)
    configuration: Mapped[dict[str, object]] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=_utcnow
    )


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint(
            "exchange",
            "symbol",
            "instrument_type",
            name="uq_assets_exchange_symbol_instrument_type",
        ),
        CheckConstraint(_in_list("asset_class", AssetClass), name="asset_class"),
        CheckConstraint(_in_list("instrument_type", InstrumentType), name="instrument_type"),
        CheckConstraint(_in_list("price_unit", PriceUnit), name="price_unit"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    asset_class: Mapped[str] = mapped_column(String(16))
    instrument_type: Mapped[str] = mapped_column(String(16))
    exchange: Mapped[str] = mapped_column(String(16))
    country: Mapped[str] = mapped_column(String(6))  # IN, US, GLOBAL
    currency: Mapped[str] = mapped_column(String(3))
    price_unit: Mapped[str] = mapped_column(String(16))
    timezone: Mapped[str] = mapped_column(String(64))
    calendar_code: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # "metadata" is reserved on declarative classes, so the attribute is named differently.
    extra_metadata: Mapped[dict[str, object]] = mapped_column("metadata", JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=_utcnow
    )


class AssetProviderMapping(Base):
    """Routes an asset to a vendor and the symbol that vendor uses for it."""

    __tablename__ = "asset_provider_mappings"
    __table_args__ = (
        UniqueConstraint("asset_id", "source_id", name="uq_asset_provider_mappings_asset_source"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id", ondelete="CASCADE"))
    provider_symbol: Mapped[str] = mapped_column(String(64))
    priority: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class PriceBar(Base):
    """One canonical daily bar per asset and trading day.

    `close` is the price as traded. Returns and risk use `adjusted_close`.
    `ingested_at` changes only when a stored value changes, so it answers
    "what did the database know on date X".
    """

    __tablename__ = "price_bars"
    __table_args__ = (
        CheckConstraint("open > 0 AND high > 0 AND low > 0 AND close > 0", name="positive_prices"),
        CheckConstraint("high >= low", name="high_not_below_low"),
        CheckConstraint("volume IS NULL OR volume >= 0", name="non_negative_volume"),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True
    )
    interval: Mapped[str] = mapped_column(String(8), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    adjusted_close: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    volume: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=_utcnow
    )


class FxRate(Base):
    """Daily exchange rate: `rate` units of `quote_currency` per 1 unit of `base_currency`.

    USDINR = 83.2 means 1 USD buys 83.2 INR.
    """

    __tablename__ = "fx_rates"
    __table_args__ = (
        CheckConstraint("rate > 0", name="positive_rate"),
        CheckConstraint("base_currency <> quote_currency", name="distinct_currencies"),
    )

    base_currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    quote_currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_sources.id"))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=_utcnow
    )
