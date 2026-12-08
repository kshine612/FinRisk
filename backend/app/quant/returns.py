"""Return calculations on price series indexed by date.

Conventions: prices come from `adjusted_close`; returns are log returns unless named
`simple_returns`. Nothing is ever filled with a zero return: a date missing from either
series is dropped, never invented.
"""

from typing import Literal

import numpy as np
import pandas as pd

Period = Literal["daily", "weekly", "monthly"]
_RESAMPLE_RULES = {"weekly": "W-FRI", "monthly": "ME"}


def _require_positive(prices: pd.Series) -> None:
    if (prices <= 0).any():
        raise ValueError("prices must be positive to compute returns")


def log_returns(prices: pd.Series) -> pd.Series:
    """Log returns. The first observation has no return and is dropped."""
    _require_positive(prices)
    result: pd.Series = np.log(prices).diff().dropna()
    return result


def simple_returns(prices: pd.Series) -> pd.Series:
    _require_positive(prices)
    return prices.pct_change().dropna()


def period_prices(prices: pd.Series, period: Period) -> pd.Series:
    """Last price of each week (ending Friday) or month, labelled by its last trading date.

    Periods with no trading are dropped. Labels are real observation dates, so an
    incomplete final period is never dated in the future.
    """
    if period == "daily":
        return prices
    resampler = prices.resample(_RESAMPLE_RULES[period])
    last_prices = resampler.last().dropna()
    last_dates = prices.index.to_series().resample(_RESAMPLE_RULES[period]).last().dropna()
    result = pd.Series(last_prices.to_numpy(), index=pd.DatetimeIndex(last_dates.to_numpy()))
    result.name = prices.name
    return result


def convert_prices(prices: pd.Series, fx_rate: pd.Series) -> pd.Series:
    """Express prices in another currency using `fx_rate` (target currency per 1 unit).

    Only dates present in both series are kept. Convert prices first and take returns
    afterwards, so a gap in one series never turns into a return over a mismatched span.
    """
    aligned = pd.concat([prices, fx_rate], axis=1, join="inner")
    converted = aligned.iloc[:, 0] * aligned.iloc[:, 1]
    converted.name = prices.name
    return converted
