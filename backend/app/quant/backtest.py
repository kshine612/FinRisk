"""Walk-forward backtest of allocation strategies.

At each rebalance date a strategy picks weights using only the `lookback` days before it, then
holds them (letting weights drift with prices) until the next rebalance. Nothing after the
rebalance date is used to choose the weights, so results are out-of-sample.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.quant import portfolio as qp
from app.quant import risk
from app.quant.risk import TRADING_DAYS

STRATEGIES = ("equal_weight", "min_variance", "risk_parity", "max_sharpe", "current")
MAX_CURVE_POINTS = 250


class BacktestError(ValueError):
    pass


@dataclass
class BacktestResult:
    strategy: str
    dates: list[pd.Timestamp]  # equity curve dates, starting at the first invested day
    values: list[float]  # growth of 1.0
    total_return: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    max_drawdown: float
    average_turnover: float  # mean one-way turnover per rebalance
    rebalances: int
    fallbacks: int  # rebalances where the optimizer failed and equal weights were used
    final_weights: dict[str, float] = field(default_factory=dict)


def _target_weights(
    strategy: str,
    history: pd.DataFrame,
    current: pd.Series | None,
    max_weight: float,
) -> tuple[pd.Series, bool]:
    n = history.shape[1]
    equal = pd.Series(1.0 / n, index=history.columns)
    if strategy == "equal_weight":
        return equal, False
    if strategy == "current":
        if current is None:
            raise BacktestError("Current weights are not available")
        return current, False
    try:
        result = qp.optimize_weights(history, strategy, max_weight=max_weight)  # type: ignore[arg-type]
    except qp.OptimizationError:
        return equal, True
    return result.weights, False


def run_backtest(
    asset_log_returns: pd.DataFrame,
    strategy: str,
    *,
    lookback: int,
    rebalance_every: int,
    cost_bps: float = 0.0,
    max_weight: float = 1.0,
    current_weights: pd.Series | None = None,
) -> BacktestResult:
    if strategy not in STRATEGIES:
        raise BacktestError(f"Unknown strategy {strategy!r}")
    if asset_log_returns.shape[1] < 2:
        raise BacktestError("Backtesting needs at least two assets")
    total = len(asset_log_returns)
    if total < lookback + rebalance_every:
        raise BacktestError(
            f"{total} daily returns is too few for a lookback of {lookback} plus one "
            f"{rebalance_every}-day holding period"
        )

    cost = cost_bps / 10_000.0
    columns = list(asset_log_returns.columns)
    values = asset_log_returns.to_numpy()
    nav = 1.0
    drifted: np.ndarray | None = None
    daily: list[float] = []
    dates: list[pd.Timestamp] = []
    curve: list[float] = []
    turnovers: list[float] = []
    fallbacks = 0
    final = np.full(len(columns), 1.0 / len(columns))

    for start in range(lookback, total, rebalance_every):
        end = min(start + rebalance_every, total)
        history = asset_log_returns.iloc[start - lookback : start]
        target, fell_back = _target_weights(strategy, history, current_weights, max_weight)
        fallbacks += int(fell_back)
        w = target.reindex(columns).to_numpy(dtype=float)
        trade = float(np.abs(w - drifted).sum()) if drifted is not None else float(w.sum())
        if drifted is not None:
            turnovers.append(trade / 2.0)
        fee = cost * trade
        block = np.exp(np.cumsum(values[start:end], axis=0))  # growth of 1 in each asset
        path = block @ w  # portfolio value per unit invested at the rebalance
        previous = np.concatenate([[1.0], path[:-1]])
        steps = path / previous - 1.0
        steps[0] = (1.0 + steps[0]) * (1.0 - fee) - 1.0  # trading costs hit the first day
        for offset, step in enumerate(steps):
            nav *= 1.0 + step
            daily.append(float(step))
            dates.append(asset_log_returns.index[start + offset])
            curve.append(nav)
        drifted = block[-1] * w / path[-1]
        final = drifted

    log_ret = pd.Series(np.log1p(daily), index=pd.DatetimeIndex(dates))
    drawdown = risk.max_drawdown(log_ret)
    vol = float(log_ret.std(ddof=1) * np.sqrt(TRADING_DAYS))
    ann = float(log_ret.mean() * TRADING_DAYS)
    step = max(1, len(curve) // MAX_CURVE_POINTS + (1 if len(curve) % MAX_CURVE_POINTS else 0))
    keep = sorted(set(range(0, len(curve), step)) | {len(curve) - 1})
    return BacktestResult(
        strategy=strategy,
        dates=[dates[i] for i in keep],
        values=[curve[i] for i in keep],
        total_return=nav - 1.0,
        annualized_return=float(np.expm1(ann)),
        annualized_volatility=vol,
        sharpe_ratio=(ann / vol) if vol > 1e-12 else None,
        max_drawdown=drawdown.depth,
        average_turnover=float(np.mean(turnovers)) if turnovers else 0.0,
        rebalances=len(turnovers) + 1,
        fallbacks=fallbacks,
        final_weights={c: float(x) for c, x in zip(columns, final / final.sum(), strict=True)},
    )
