"""Simple, honest price forecasts: a probability cone from a volatility estimate.

The model is deliberately plain. Log returns are treated as normal with a volatility estimated
by an exponentially weighted moving average (RiskMetrics, lambda 0.94) and a drift that is either
zero or the historical mean. The result is a range of plausible prices, not a point prediction,
and `backtest_cone` measures how often the real price landed inside the range.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from scipy.stats import norm

from app.quant.risk import TRADING_DAYS

EWMA_LAMBDA = 0.94
LEVELS = (5, 25, 50, 75, 95)
Drift = Literal["zero", "historical"]


@dataclass(frozen=True)
class ConePoint:
    day: int
    bands: dict[int, float]  # percentile -> price


@dataclass(frozen=True)
class Cone:
    last_price: float
    daily_volatility: float
    daily_drift: float
    points: list[ConePoint]


@dataclass(frozen=True)
class CalibrationResult:
    forecasts: int
    coverage_90: float  # share of outcomes inside the 5-95 band; ideal is 0.90
    coverage_50: float  # share inside the 25-75 band; ideal is 0.50
    median_abs_error: float  # median of |actual / forecast median - 1|


def ewma_volatility(log_returns: pd.Series, lam: float = EWMA_LAMBDA) -> float:
    """Daily volatility from an exponentially weighted variance, seeded with the full-sample one."""
    values = log_returns.to_numpy(dtype=float)
    variance = float(np.var(values[: min(len(values), 30)], ddof=1)) if len(values) > 2 else 0.0
    for r in values:
        variance = lam * variance + (1.0 - lam) * r * r
    return float(np.sqrt(variance))


def build_cone(
    prices: pd.Series, horizon: int, *, lookback: int = TRADING_DAYS, drift: Drift = "zero"
) -> Cone:
    """Cone of plausible prices for each of the next `horizon` trading days."""
    window = prices.tail(lookback + 1)
    returns = np.log(window).diff().dropna()
    if len(returns) < 30:
        raise ValueError("Need at least 30 daily returns to build a cone")
    sigma = ewma_volatility(returns)
    mu = float(returns.mean()) if drift == "historical" else 0.0
    last = float(prices.iloc[-1])
    # Checkpoints: every day up to 30, then roughly 30 evenly spaced ones.
    days = sorted(
        set(range(1, min(horizon, 30) + 1)) | set(np.linspace(1, horizon, 30).astype(int))
    )
    points = [
        ConePoint(
            day=d,
            bands={
                level: float(last * np.exp(mu * d + norm.ppf(level / 100.0) * sigma * np.sqrt(d)))
                for level in LEVELS
            },
        )
        for d in days
    ]
    return Cone(last_price=last, daily_volatility=sigma, daily_drift=mu, points=points)


def backtest_cone(
    prices: pd.Series,
    horizon: int,
    *,
    lookback: int = TRADING_DAYS,
    drift: Drift = "zero",
    step: int = 5,
) -> CalibrationResult | None:
    """Re-run the cone from past dates and check it against what really happened.

    Origins are `step` days apart, so outcomes overlap; read the coverage as a rough guide.
    Returns None when the history is too short for at least 20 forecasts.
    """
    values = prices.reset_index(drop=True)
    origins = list(range(lookback, len(values) - horizon, step))
    if len(origins) < 20:
        return None
    inside90 = inside50 = 0
    errors: list[float] = []
    for t in origins:
        cone = build_cone(values.iloc[: t + 1], horizon, lookback=lookback, drift=drift)
        final = cone.points[-1].bands
        actual = float(values.iloc[t + horizon])
        inside90 += final[5] <= actual <= final[95]
        inside50 += final[25] <= actual <= final[75]
        errors.append(abs(actual / final[50] - 1.0))
    n = len(origins)
    return CalibrationResult(
        forecasts=n,
        coverage_90=inside90 / n,
        coverage_50=inside50 / n,
        median_abs_error=float(np.median(errors)),
    )
