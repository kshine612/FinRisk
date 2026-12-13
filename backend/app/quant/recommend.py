"""Turning a risk preference into a diversified allocation.

Three profiles map to three classic objectives (minimum variance, risk parity, maximum Sharpe),
each with a cap on any single asset. The optimal weights are then tilted a little towards assets
with a better outlook score. This is a transparent rule of thumb computed on past prices, not a
forecast and not financial advice.
"""

import math
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from app.quant.portfolio import Objective, optimize_weights

Risk = Literal["conservative", "balanced", "aggressive"]
RISKS: tuple[Risk, ...] = ("conservative", "balanced", "aggressive")

# A tilt of 0.6x (score 0) to 1.4x (score 100) leaves a neutral score (50) unchanged.
TILT_LOW, TILT_HIGH = 0.6, 1.4


@dataclass(frozen=True)
class Profile:
    risk: Risk
    objective: Objective
    max_weight: float
    title: str
    description: str


PROFILES: dict[Risk, Profile] = {
    "conservative": Profile(
        "conservative",
        "min_variance",
        0.45,
        "Conservative",
        "Minimises swings: favours the steadiest assets and spreads the rest.",
    ),
    "balanced": Profile(
        "balanced",
        "risk_parity",
        0.40,
        "Balanced",
        "Each asset contributes a similar share of the risk, so no single one dominates.",
    ),
    "aggressive": Profile(
        "aggressive",
        "max_sharpe",
        0.40,
        "Growth",
        "Leans towards the assets that earned the most per unit of risk in the past.",
    ),
}


def tilt_weights(weights: pd.Series, scores: pd.Series) -> pd.Series:
    """Scale each weight by its outlook score (0-100) and renormalise."""
    factor = TILT_LOW + (TILT_HIGH - TILT_LOW) * scores.reindex(weights.index).fillna(50.0) / 100.0
    tilted = weights * factor
    return tilted / tilted.sum()


def allocate(
    returns: pd.DataFrame, scores: pd.Series, profile: Profile, risk_free_rate: float = 0.0
) -> tuple[pd.Series, bool]:
    """Weights for a profile (summing to 1) and whether the optimiser converged."""
    n = returns.shape[1]
    cap = max(profile.max_weight, 1.0 / n + 1e-6)  # the cap must still allow full investment
    result = optimize_weights(
        returns, profile.objective, max_weight=min(cap, 1.0), risk_free_rate=risk_free_rate
    )
    weights = result.weights[result.weights > 0]
    return tilt_weights(weights, scores), result.converged


def rank_score(outlook: float, sharpe: float) -> float:
    """0-100 blend of the outlook score and the historical Sharpe ratio (clipped to -1..2)."""
    sharpe_part = 0.0 if math.isnan(sharpe) else (min(max(sharpe, -1.0), 2.0) + 1.0) / 3.0 * 100.0
    return 0.5 * outlook + 0.5 * sharpe_part
