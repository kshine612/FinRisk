"""Deterministic synthetic provider for development and tests.

Series are generated from a fixed anchor date with a seed derived from the vendor symbol, so
any requested range is a slice of the same path. Weekdays only; there is no holiday calendar.
The data is fake: it must never feed a result that looks like a real market outcome.
"""

import random
import zlib
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.modules.market_data.interfaces import AssetRef, FxRatePoint, Interval, RawBar

ANCHOR = date(2015, 1, 1)
CENT = Decimal("0.000001")
_FX_PLACES = Decimal("0.00000001")


def _q(value: float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class DemoProvider:
    name = "demo"

    def supports(self, asset: AssetRef) -> bool:
        return True

    def fetch_bars(
        self, asset: AssetRef, interval: Interval, start: date, end: date
    ) -> list[RawBar]:
        if interval != "1d":
            raise ValueError(f"Unsupported interval: {interval}")
        if end < start:
            return []

        is_spot = asset.exchange == "GLOBAL"  # OTC spot gold: no volume, lower volatility
        rng = random.Random(zlib.crc32(asset.provider_symbol.encode()))
        price = 1800.0 if is_spot else rng.uniform(50.0, 500.0)
        daily_drift, daily_vol = (0.0002, 0.009) if is_spot else (0.0004, 0.016)

        bars: list[RawBar] = []
        day = ANCHOR
        while day <= end:
            if day.weekday() < 5:
                open_price = price * (1 + rng.gauss(0, daily_vol / 4))
                close_price = open_price * (1 + rng.gauss(daily_drift, daily_vol))
                high = max(open_price, close_price) * (1 + abs(rng.gauss(0, daily_vol / 3)))
                low = min(open_price, close_price) * (1 - abs(rng.gauss(0, daily_vol / 3)))
                volume = None if is_spot else Decimal(rng.randint(100_000, 5_000_000))
                if day >= start:
                    close_q = _q(close_price)
                    bars.append(
                        RawBar(
                            trade_date=day,
                            open=_q(open_price),
                            high=_q(high),
                            low=_q(low),
                            close=close_q,
                            adjusted_close=close_q,
                            volume=volume,
                        )
                    )
                price = close_price
            day += timedelta(days=1)
        return bars


_DEMO_FX_START = {"USDINR": 83.0}


class DemoFxProvider:
    """Deterministic synthetic exchange rates, weekdays only, from the same fixed anchor."""

    name = "demo"

    def fetch_rates(self, base: str, quote: str, start: date, end: date) -> list[FxRatePoint]:
        if end < start:
            return []
        pair = f"{base}{quote}"
        rng = random.Random(zlib.crc32(pair.encode()))
        rate = _DEMO_FX_START.get(pair, rng.uniform(0.5, 150.0))
        points: list[FxRatePoint] = []
        day = ANCHOR
        while day <= end:
            if day.weekday() < 5:
                rate *= 1 + rng.gauss(0.0001, 0.003)
                if day >= start:
                    points.append(
                        FxRatePoint(day, Decimal(str(rate)).quantize(_FX_PLACES, ROUND_HALF_UP))
                    )
            day += timedelta(days=1)
        return points
