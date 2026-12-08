from datetime import date
from decimal import Decimal

import pytest

from app.modules.market_data.validation import validate_bar
from tests.helpers import make_bar

TODAY = date(2026, 12, 8)
DAY = date(2026, 12, 1)


def test_valid_bar_passes() -> None:
    assert validate_bar(make_bar(DAY), TODAY) is None


def test_missing_volume_and_adjusted_close_are_allowed() -> None:
    assert validate_bar(make_bar(DAY, volume=None, adjusted_close=None), TODAY) is None


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"open": Decimal("0")}, "prices must be positive"),
        ({"low": Decimal("-1")}, "prices must be positive"),
        ({"adjusted_close": Decimal("0")}, "adjusted_close must be positive"),
        ({"high": Decimal("99")}, "high is below open or close"),
        ({"low": Decimal("101")}, "low is above open or close"),
        ({"volume": Decimal("-5")}, "volume must not be negative"),
        ({"trade_date": date(2026, 12, 9)}, "trade_date is in the future"),
    ],
)
def test_invalid_bars_are_rejected_with_a_reason(overrides: dict[str, object], reason: str) -> None:
    bar = make_bar(DAY, **overrides)
    assert validate_bar(bar, TODAY) == reason
