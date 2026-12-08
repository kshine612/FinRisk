from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.modules.market_data.interfaces import RawBar


@dataclass(frozen=True, slots=True)
class RejectedBar:
    trade_date: date
    reason: str


def validate_bar(bar: RawBar, today: date) -> str | None:
    """Return why the bar is invalid, or None. Bad rows are rejected, never coerced."""
    prices = (bar.open, bar.high, bar.low, bar.close)
    if any(p <= 0 for p in prices):
        return "prices must be positive"
    if bar.adjusted_close is not None and bar.adjusted_close <= 0:
        return "adjusted_close must be positive"
    if bar.high < max(bar.open, bar.close):
        return "high is below open or close"
    if bar.low > min(bar.open, bar.close):
        return "low is above open or close"
    if bar.volume is not None and bar.volume < Decimal(0):
        return "volume must not be negative"
    if bar.trade_date > today:
        return "trade_date is in the future"
    return None
