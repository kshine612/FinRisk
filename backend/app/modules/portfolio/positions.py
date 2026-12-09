"""Position accounting from a transaction ledger, using the average cost method.

Pure code: no database, no web framework. Money is Decimal throughout.
Within a day, buys are processed before sells, so a same-day round trip is allowed.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0")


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


@dataclass
class Position:
    asset_id: UUID
    quantity: Decimal = ZERO
    cost_basis: Decimal = ZERO  # total cost of the units still held, fees included
    realized_pnl: Decimal = ZERO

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
            continue
        if entry.quantity > position.quantity:
            raise InsufficientPositionError(
                entry.asset_id, entry.trade_date, position.quantity, entry.quantity
            )
        average = position.cost_basis / position.quantity
        released = entry.quantity * average
        position.realized_pnl += entry.quantity * entry.price - entry.fees - released
        position.cost_basis -= released
        position.quantity -= entry.quantity
        if position.quantity == 0:
            position.cost_basis = ZERO
    return positions
