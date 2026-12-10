"""Position accounting from a transaction ledger, using the average cost method.

Pure code: no database, no web framework. Money is Decimal throughout.
Within a day, buys are processed before sells, so a same-day round trip is allowed.

Each entry may carry `fx_rate`, the base currency per 1 unit of the asset's currency on the trade
date. Cost is then tracked twice: in the asset's currency, and in the base currency at the rates
of the days the units were bought. A sale releases cost at the average in each currency, so the
base-currency P&L includes the effect of the exchange rate moving between buy and sell.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0")
ONE = Decimal("1")


class InsufficientPositionError(ValueError):
    def __init__(self, asset_id: UUID, trade_date: date, held: Decimal, selling: Decimal) -> None:
        super().__init__(f"Selling {selling} but only {held} held on {trade_date}")
        self.asset_id = asset_id
        self.trade_date = trade_date
        self.held = held
        self.selling = selling


@dataclass(frozen=True)
class Entry:
    asset_id: UUID
    side: str
    trade_date: date
    quantity: Decimal
    price: Decimal
    fees: Decimal
    fx_rate: Decimal = ONE


@dataclass
class Position:
    asset_id: UUID
    quantity: Decimal = ZERO
    cost_basis: Decimal = ZERO  # total cost of the units still held, fees included
    realized_pnl: Decimal = ZERO
    cost_basis_base: Decimal = ZERO  # cost of the units still held, at the trade-date rates
    realized_pnl_base: Decimal = ZERO

    @property
    def average_cost(self) -> Decimal | None:
        return self.cost_basis / self.quantity if self.quantity > 0 else None


def compute_positions(entries: Iterable[Entry]) -> dict[UUID, Position]:
    ordered = sorted(entries, key=lambda e: (e.trade_date, 0 if e.side == "BUY" else 1))
    positions: dict[UUID, Position] = {}
    for entry in ordered:
        position = positions.setdefault(entry.asset_id, Position(entry.asset_id))
        if entry.side == "BUY":
            position.quantity += entry.quantity
            position.cost_basis += entry.quantity * entry.price + entry.fees
            position.cost_basis_base += (entry.quantity * entry.price + entry.fees) * entry.fx_rate
            continue
        if entry.quantity > position.quantity:
            raise InsufficientPositionError(
                entry.asset_id, entry.trade_date, position.quantity, entry.quantity
            )
        average = position.cost_basis / position.quantity
        released = entry.quantity * average
        released_base = entry.quantity * (position.cost_basis_base / position.quantity)
        position.realized_pnl += entry.quantity * entry.price - entry.fees - released
        position.realized_pnl_base += (
            entry.quantity * entry.price - entry.fees
        ) * entry.fx_rate - released_base
        position.cost_basis -= released
        position.cost_basis_base -= released_base
        position.quantity -= entry.quantity
        if position.quantity == 0:
            position.cost_basis = ZERO
            position.cost_basis_base = ZERO
    return positions
