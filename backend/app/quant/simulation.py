"""Monte Carlo simulation of a constant-weight portfolio.

Two ways to generate daily returns for each path:

* ``bootstrap``: resample whole historical days with replacement. Keeps the correlations between
  assets and the fat tails of the sample, but treats days as independent (no volatility clustering).
* ``normal``: draw from a multivariate normal with the sample mean and covariance. Smooth, but
  understates extreme days.

Either way the paths are only as informative as the history they come from.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

Method = Literal["bootstrap", "normal"]
BAND_LEVELS = (5, 25, 50, 75, 95)
_CHUNK = 500  # paths per batch, to bound memory for long horizons
_MAX_CHECKPOINTS = 30


@dataclass(frozen=True)
class SimulationResult:
    horizon: int
    paths: int
    method: str
    checkpoints: np.ndarray  # day numbers, starting at 0
    bands: dict[int, np.ndarray]  # percentile -> portfolio value multiple at each checkpoint
    terminal: np.ndarray  # value multiple at the horizon, one per path
    max_drawdown: np.ndarray  # worst peak-to-trough fall within each path

    def terminal_percentile(self, level: float) -> float:
        return float(np.percentile(self.terminal, level))

    @property
    def probability_of_loss(self) -> float:
        return float(np.mean(self.terminal < 1.0))

    @property
    def expected_return(self) -> float:
        return float(np.mean(self.terminal) - 1.0)

    def expected_shortfall(self, tail: float = 0.05) -> float:
        """Average loss (as a fraction) over the worst `tail` share of paths; 0 if none lost."""
        ordered = np.sort(self.terminal)
        worst = ordered[: max(1, int(np.ceil(tail * len(ordered))))]
        return float(max(0.0, 1.0 - np.mean(worst)))

    def drawdown_percentile(self, level: float) -> float:
        return float(np.percentile(self.max_drawdown, level))


def _checkpoints(horizon: int) -> np.ndarray:
    count = min(horizon, _MAX_CHECKPOINTS)
    return np.unique(np.linspace(0, horizon, count + 1).round().astype(int))


def simulate_portfolio(
    asset_log_returns: pd.DataFrame,
    weights: pd.Series,
    *,
    horizon: int,
    paths: int,
    method: Method = "bootstrap",
    seed: int = 0,
) -> SimulationResult:
    if horizon < 1 or paths < 1:
        raise ValueError("horizon and paths must be positive")
    if method not in ("bootstrap", "normal"):
        raise ValueError(f"Unknown method {method!r}")
    columns = list(weights.index)
    data = asset_log_returns[columns].to_numpy()
    if len(data) < 2:
        raise ValueError("Need at least two days of history")
    w = weights.to_numpy()
    rng = np.random.default_rng(seed)
    mean = data.mean(axis=0)
    cov = np.atleast_2d(np.cov(data, rowvar=False))

    checkpoints = _checkpoints(horizon)
    at_checkpoint = np.empty((paths, len(checkpoints)))
    terminal = np.empty(paths)
    drawdown = np.empty(paths)

    for start in range(0, paths, _CHUNK):
        size = min(_CHUNK, paths - start)
        if method == "bootstrap":
            sample = data[rng.integers(0, len(data), size=(size, horizon))]
        else:
            sample = rng.multivariate_normal(mean, cov, size=(size, horizon), method="cholesky")
        # Simple returns add across assets, so combine them and go back to log returns.
        daily = np.log1p(np.expm1(sample) @ w)
        values = np.exp(np.concatenate([np.zeros((size, 1)), np.cumsum(daily, axis=1)], axis=1))
        peaks = np.maximum.accumulate(values, axis=1)
        block = slice(start, start + size)
        at_checkpoint[block] = values[:, checkpoints]
        terminal[block] = values[:, -1]
        drawdown[block] = (1.0 - values / peaks).max(axis=1)

    bands = {level: np.percentile(at_checkpoint, level, axis=0) for level in BAND_LEVELS}
    return SimulationResult(horizon, paths, method, checkpoints, bands, terminal, drawdown)
