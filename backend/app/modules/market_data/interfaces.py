"""Public contract of the market data module.

Vendor adapters implement `MarketDataProvider` and return `RawBar` values. Vendor-specific
response formats never leave an adapter.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

Interval = Literal["1d"]  # intraday is added later


class ProviderError(Exception):
    """Base class for adapter failures, so other modules never see vendor exceptions."""


class ProviderUnavailableError(ProviderError):
    """The vendor could not be reached or rate-limited the request. Safe to retry."""


class ProviderDataError(ProviderError):
    """The vendor answered with something the adapter cannot interpret."""


@dataclass(frozen=True, slots=True)
class AssetRef:
    asset_id: UUID
    provider_symbol: str
    currency: str
    exchange: str


@dataclass(frozen=True, slots=True)
class RawBar:
    trade_date: date  # exchange-calendar date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal  # as traded, not adjusted
    adjusted_close: Decimal | None
    volume: Decimal | None  # None for OTC spot gold


class MarketDataProvider(Protocol):
    name: str

    def supports(self, asset: AssetRef) -> bool: ...

    def fetch_bars(
        self, asset: AssetRef, interval: Interval, start: date, end: date
    ) -> list[RawBar]: ...


@dataclass(frozen=True, slots=True)
class FxRatePoint:
    rate_date: date
    rate: Decimal  # units of the quote currency per 1 unit of the base currency


class FxProvider(Protocol):
    name: str

    def fetch_rates(self, base: str, quote: str, start: date, end: date) -> list[FxRatePoint]: ...
