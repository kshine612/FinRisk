from datetime import date
from uuid import uuid4

import pytest

from app.modules.market_data.interfaces import AssetRef
from app.modules.market_data.providers.demo import DemoFxProvider, DemoProvider
from app.modules.market_data.validation import validate_bar

EQUITY = AssetRef(uuid4(), "RELIANCE", "INR", "NSE")
SPOT_GOLD = AssetRef(uuid4(), "XAUUSD", "USD", "GLOBAL")
START, END = date(2024, 1, 1), date(2024, 3, 31)


def test_output_is_deterministic() -> None:
    first = DemoProvider().fetch_bars(EQUITY, "1d", START, END)
    second = DemoProvider().fetch_bars(EQUITY, "1d", START, END)
    assert first == second
    assert first


def test_any_range_is_a_slice_of_the_same_series() -> None:
    provider = DemoProvider()
    full = provider.fetch_bars(EQUITY, "1d", START, END)
    part = provider.fetch_bars(EQUITY, "1d", date(2024, 2, 1), date(2024, 2, 29))
    assert part == [bar for bar in full if date(2024, 2, 1) <= bar.trade_date <= date(2024, 2, 29)]


def test_only_weekdays_are_generated() -> None:
    bars = DemoProvider().fetch_bars(EQUITY, "1d", START, END)
    assert all(bar.trade_date.weekday() < 5 for bar in bars)


def test_generated_bars_pass_validation() -> None:
    bars = DemoProvider().fetch_bars(EQUITY, "1d", START, END)
    assert all(validate_bar(bar, date(2030, 1, 1)) is None for bar in bars)


def test_spot_gold_has_no_volume_and_equities_do() -> None:
    provider = DemoProvider()
    assert all(bar.volume is None for bar in provider.fetch_bars(SPOT_GOLD, "1d", START, END))
    assert all(bar.volume is not None for bar in provider.fetch_bars(EQUITY, "1d", START, END))


def test_different_symbols_produce_different_series() -> None:
    other = AssetRef(uuid4(), "TCS", "INR", "NSE")
    provider = DemoProvider()
    assert provider.fetch_bars(EQUITY, "1d", START, END) != provider.fetch_bars(
        other, "1d", START, END
    )


def test_empty_when_end_is_before_start() -> None:
    assert DemoProvider().fetch_bars(EQUITY, "1d", END, START) == []


def test_unsupported_interval_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported interval"):
        DemoProvider().fetch_bars(EQUITY, "1h", START, END)  # type: ignore[arg-type]


def test_demo_fx_is_deterministic_positive_and_weekday_only() -> None:
    provider = DemoFxProvider()
    first = provider.fetch_rates("USD", "INR", START, END)
    assert first == provider.fetch_rates("USD", "INR", START, END)
    assert first
    assert all(point.rate > 0 and point.rate_date.weekday() < 5 for point in first)
    assert all(40 < point.rate < 300 for point in first)  # an INR-per-USD scale, not 1.0


def test_demo_fx_range_is_a_slice_of_the_same_series() -> None:
    provider = DemoFxProvider()
    full = provider.fetch_rates("USD", "INR", START, END)
    part = provider.fetch_rates("USD", "INR", date(2024, 2, 1), date(2024, 2, 29))
    assert part == [p for p in full if date(2024, 2, 1) <= p.rate_date <= date(2024, 2, 29)]
    assert provider.fetch_rates("USD", "INR", END, START) == []
