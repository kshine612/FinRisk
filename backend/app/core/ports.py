"""Contracts that let feature modules use each other's data without importing each other.

A module that needs price history depends on `PriceHistorySource`. The API layer wires in an
implementation built on the market data module (see app/api/wiring.py).
"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol
from uuid import UUID

import pandas as pd


@dataclass(frozen=True)
class PriceHistory:
    """Daily bars for one asset.

    `frame` has a DatetimeIndex (one row per trading day, ascending) and float columns
    open, high, low, close, adjusted_close and volume. Prices are in `currency`.
    `synthetic` is true when any bar came from a synthetic (demo) data source.
    """

    asset_id: UUID
    symbol: str
    currency: str
    frame: pd.DataFrame
    synthetic: bool
    asset_class: str = "EQUITY"  # "EQUITY" or "GOLD"


@dataclass(frozen=True)
class AssetRef:
    """An active asset in the catalogue."""

    asset_id: UUID
    symbol: str
    name: str
    asset_class: str
    currency: str


class PriceHistorySource(Protocol):
    def list_assets(self) -> list[AssetRef]:
        """Every active asset, ordered by symbol."""
        ...

    def history(
        self, asset_id: UUID, *, start: date | None = None, end: date | None = None
    ) -> PriceHistory:
        """Bars for an asset. Raises NotFoundError for an unknown asset; an asset with no
        stored bars returns an empty frame."""
        ...

    def fx_series(
        self, base: str, quote: str, *, start: date | None = None, end: date | None = None
    ) -> pd.Series:
        """Daily rates, `quote` units per 1 `base` unit, for exactly this pair (empty if none)."""
        ...


def get_price_history_source() -> PriceHistorySource:
    """FastAPI dependency, replaced by the API layer at startup."""
    raise RuntimeError("PriceHistorySource is not wired; call app.api.wiring.wire_dependencies")


def require_admin() -> None:
    """FastAPI dependency that rejects non-admin callers, replaced by the API layer."""
    raise RuntimeError("Admin check is not wired; call app.api.wiring.wire_dependencies")


def get_current_user_id() -> UUID:
    """FastAPI dependency giving the authenticated user's id, replaced by the API layer."""
    raise RuntimeError("Current user is not wired; call app.api.wiring.wire_dependencies")
