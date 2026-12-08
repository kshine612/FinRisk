"""Risk metrics on log-return series.

VaR and CVaR are historical: the loss, as a fraction of value, at the chosen confidence.
A 1-day 95% VaR of 0.02 means that on 5% of historical days the loss was at least 2%.
They describe the past sample and do not bound future losses.
"""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS = 252
MIN_OBSERVATIONS = 250
# Daily-return spreads below this are float noise, not risk: a ratio over them is meaningless.
_NEGLIGIBLE = 1e-12


class InsufficientDataError(ValueError):
    def __init__(self, available: int, required: int) -> None:
        super().__init__(f"{available} observations available, {required} required")
        self.available = available
        self.required = required


@dataclass(frozen=True)
class Drawdown:
    depth: float  # fraction of the peak value lost, 0 when the series never fell
    peak_date: pd.Timestamp | None
    trough_date: pd.Timestamp | None


def ensure_observations(returns: pd.Series, minimum: int = MIN_OBSERVATIONS) -> None:
    if len(returns) < minimum:
        raise InsufficientDataError(len(returns), minimum)


def _period_risk_free(risk_free_rate: float, periods: int) -> float:
    """Per-period log risk-free return from an annual simple rate."""
    return math.log1p(risk_free_rate) / periods


def annualized_return(log_returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    """Geometric average yearly return implied by the mean log return."""
    return float(math.expm1(log_returns.mean() * periods))


def annualized_volatility(log_returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    return float(log_returns.std(ddof=1) * math.sqrt(periods))


def sharpe_ratio(
    log_returns: pd.Series, risk_free_rate: float = 0.0, periods: int = TRADING_DAYS
) -> float:
    excess = log_returns - _period_risk_free(risk_free_rate, periods)
    spread = float(excess.std(ddof=1))
    if spread < _NEGLIGIBLE:
        return math.nan
    return float(excess.mean() / spread * math.sqrt(periods))


def sortino_ratio(
    log_returns: pd.Series, risk_free_rate: float = 0.0, periods: int = TRADING_DAYS
) -> float:
    excess = log_returns - _period_risk_free(risk_free_rate, periods)
    downside = float(np.sqrt(np.mean(np.minimum(excess.to_numpy(), 0.0) ** 2)))
    if downside < _NEGLIGIBLE:
        return math.nan
    return float(excess.mean() / downside * math.sqrt(periods))


def max_drawdown(log_returns: pd.Series) -> Drawdown:
    """Largest peak-to-trough fall of the compounded value, starting from 1.0."""
    wealth = np.concatenate([[1.0], np.exp(log_returns.cumsum().to_numpy())])
    dates: list[pd.Timestamp | None] = [None, *log_returns.index]
    drawdowns = 1.0 - wealth / np.maximum.accumulate(wealth)
    trough = int(np.argmax(drawdowns))
    depth = float(drawdowns[trough])
    if depth <= 0.0:
        return Drawdown(0.0, None, None)
    peak = int(np.argmax(wealth[: trough + 1]))
    return Drawdown(depth, dates[peak], dates[trough])


def _check_confidence(confidence: float) -> None:
    if not 0.5 < confidence < 1.0:
        raise ValueError("confidence must be between 0.5 and 1")


def historical_var(log_returns: pd.Series, confidence: float = 0.95) -> float:
    _check_confidence(confidence)
    quantile = float(np.quantile(log_returns.to_numpy(), 1.0 - confidence))
    return max(0.0, 1.0 - math.exp(quantile))


def historical_cvar(log_returns: pd.Series, confidence: float = 0.95) -> float:
    """Average loss on the days at or beyond the VaR threshold."""
    _check_confidence(confidence)
    values = log_returns.to_numpy()
    quantile = float(np.quantile(values, 1.0 - confidence))
    tail = values[values <= quantile]
    return max(0.0, 1.0 - math.exp(float(tail.mean())))


def correlation_matrix(returns: pd.DataFrame) -> pd.DataFrame:
    """Pearson correlation on dates where every asset has a return."""
    return returns.dropna().corr()
