"""Stress testing: hypothetical shocks and the worst windows in the historical sample.

Hypothetical scenarios are assumptions, not forecasts. A shock is a fractional price change
(-0.2 is a 20% fall); `fx` is the change in the value of foreign currencies against the base
currency, so it only touches assets priced in another currency.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Shock:
    name: str
    description: str
    equity: float = 0.0
    gold: float = 0.0
    fx: float = 0.0


@dataclass(frozen=True)
class Exposure:
    key: str
    asset_class: str  # "EQUITY" or "GOLD"
    currency: str
    value_base: float


@dataclass(frozen=True)
class PositionImpact:
    key: str
    change_base: float
    change_pct: float


@dataclass(frozen=True)
class ScenarioImpact:
    shock: Shock
    change_base: float
    change_pct: float
    positions: list[PositionImpact]


def apply_shock(exposures: Sequence[Exposure], shock: Shock, base_currency: str) -> ScenarioImpact:
    """Revalue each exposure: (1 + price shock) * (1 + fx shock if foreign) - 1."""
    impacts: list[PositionImpact] = []
    for exposure in exposures:
        price = shock.gold if exposure.asset_class == "GOLD" else shock.equity
        fx = shock.fx if exposure.currency != base_currency else 0.0
        factor = (1.0 + price) * (1.0 + fx)
        change = exposure.value_base * (factor - 1.0)
        pct = factor - 1.0
        impacts.append(PositionImpact(exposure.key, change, pct))
    total = sum(e.value_base for e in exposures)
    change_total = sum(i.change_base for i in impacts)
    return ScenarioImpact(shock, change_total, change_total / total if total else 0.0, impacts)


@dataclass(frozen=True)
class WorstWindow:
    horizon: int
    simple_return: float  # the worst cumulative return over `horizon` trading days
    start_date: date
    end_date: date


def worst_windows(log_returns: pd.Series, horizons: Sequence[int]) -> list[WorstWindow]:
    """The worst cumulative return over each number of consecutive trading days."""
    results: list[WorstWindow] = []
    for horizon in horizons:
        if horizon < 1 or len(log_returns) < horizon:
            continue
        rolling = log_returns.rolling(horizon).sum().dropna().to_numpy()
        pos = int(np.argmin(rolling))  # the window covers rows pos .. pos + horizon - 1
        start = pd.Timestamp(log_returns.index[pos])
        end = pd.Timestamp(log_returns.index[pos + horizon - 1])
        results.append(
            WorstWindow(horizon, float(np.expm1(rolling[pos])), start.date(), end.date())
        )
    return results
