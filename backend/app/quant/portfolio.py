"""Portfolio construction on log-return data: constant-weight returns and long-only optimizers.

Inputs are daily log returns, one column per asset, on common dates. Expected returns and
covariance are estimated from the same sample, so optimized results are in-sample: they show
what would have been best historically, not a forecast.
"""

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, minimize

from app.quant.risk import TRADING_DAYS

Objective = Literal["min_variance", "max_sharpe", "risk_parity"]
_MIN_WEIGHT = 1e-4  # weights below this are rounded to zero


class OptimizationError(ValueError):
    pass


@dataclass(frozen=True)
class OptimizationResult:
    weights: pd.Series
    converged: bool


def portfolio_log_returns(asset_log_returns: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Returns of a portfolio rebalanced to `weights` every day.

    Simple returns add across assets, log returns do not, so combine simple returns and convert.
    """
    columns = list(weights.index)
    simple = np.expm1(asset_log_returns[columns].to_numpy())
    combined = simple @ weights.to_numpy()
    return pd.Series(np.log1p(combined), index=asset_log_returns.index)


def annual_covariance(asset_log_returns: pd.DataFrame) -> pd.DataFrame:
    return asset_log_returns.cov(ddof=1) * TRADING_DAYS


def risk_contributions(asset_log_returns: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Each asset's share of portfolio variance; the shares add up to 1."""
    cov = annual_covariance(asset_log_returns[list(weights.index)])
    w = weights.to_numpy()
    marginal = cov.to_numpy() @ w
    variance = float(w @ marginal)
    if variance <= 0:
        return pd.Series(np.nan, index=weights.index)
    return pd.Series(w * marginal / variance, index=weights.index)


def optimize_weights(
    asset_log_returns: pd.DataFrame,
    objective: Objective,
    *,
    max_weight: float = 1.0,
    risk_free_rate: float = 0.0,
) -> OptimizationResult:
    """Long-only, fully invested weights, each at most `max_weight`."""
    n = asset_log_returns.shape[1]
    if n < 2:
        raise OptimizationError("Optimization needs at least two assets")
    if not 0 < max_weight <= 1 or max_weight * n < 1 - 1e-9:
        raise OptimizationError(f"max_weight {max_weight} cannot fully invest {n} assets")

    cov = annual_covariance(asset_log_returns).to_numpy()
    mu = asset_log_returns.mean().to_numpy() * TRADING_DAYS
    rf = math.log1p(risk_free_rate)

    def variance(w: np.ndarray) -> float:
        return float(w @ cov @ w)

    def neg_sharpe(w: np.ndarray) -> float:
        return -float((w @ mu - rf) / math.sqrt(max(variance(w), 1e-18)))

    def parity_error(w: np.ndarray) -> float:
        var = max(variance(w), 1e-18)
        shares = w * (cov @ w) / var
        return float(np.sum((shares - 1.0 / n) ** 2))

    objectives = {"min_variance": variance, "max_sharpe": neg_sharpe, "risk_parity": parity_error}
    result = minimize(
        objectives[objective],
        np.full(n, 1.0 / n),
        method="SLSQP",
        bounds=Bounds(0.0, max_weight),
        constraints=LinearConstraint(np.ones(n), 1.0, 1.0),
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    weights = np.clip(result.x, 0.0, max_weight)
    weights[weights < _MIN_WEIGHT] = 0.0
    total = weights.sum()
    if total <= 0 or not np.all(np.isfinite(weights)):
        raise OptimizationError("The optimizer did not produce a usable allocation")
    return OptimizationResult(
        pd.Series(weights / total, index=asset_log_returns.columns), bool(result.success)
    )
