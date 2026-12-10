"""Outlook scorecard: a transparent 0-100 score built from five simple price-based factors.

Each factor is scored 0-100 (higher is more favourable) and the overall score is their weighted
average. It describes what the price history looks like now; it does not predict anything.
"""

from dataclasses import dataclass

import pandas as pd

from app.quant.indicators import rsi, sma
from app.quant.returns import log_returns
from app.quant.risk import TRADING_DAYS, ensure_observations

MIN_HISTORY = 250
MOMENTUM_DAYS = 126
VOLATILITY_DAYS = 63

WEIGHTS = {
    "momentum": 0.30,
    "trend": 0.25,
    "volatility": 0.15,
    "drawdown": 0.15,
    "rsi": 0.15,
}


@dataclass(frozen=True)
class Factor:
    name: str
    weight: float
    score: float  # 0-100
    value: float  # the raw measurement behind the score
    explanation: str


@dataclass(frozen=True)
class Scorecard:
    score: float
    label: str
    factors: list[Factor]


def _scale(x: float, low: float, high: float) -> float:
    """Linear map of x from [low, high] to [0, 100], clipped."""
    return float(min(max((x - low) / (high - low), 0.0), 1.0) * 100.0)


def label_for(score: float) -> str:
    if score >= 70:
        return "Strong"
    if score >= 55:
        return "Positive"
    if score >= 40:
        return "Neutral"
    if score >= 25:
        return "Weak"
    return "Poor"


def score_prices(prices: pd.Series) -> Scorecard:
    """Score an ascending series of adjusted closes. Needs at least MIN_HISTORY prices."""
    returns = log_returns(prices)
    ensure_observations(returns, MIN_HISTORY)
    last = float(prices.iloc[-1])

    momentum = float(prices.iloc[-1] / prices.iloc[-1 - MOMENTUM_DAYS] - 1.0)
    sma50 = float(sma(prices, 50).iloc[-1])
    sma200 = float(sma(prices, 200).iloc[-1])
    signals = [last > sma50, last > sma200, sma50 > sma200]
    vol = float(returns.tail(VOLATILITY_DAYS).std(ddof=1) * (TRADING_DAYS**0.5))
    drawdown = float(1.0 - last / prices.tail(TRADING_DAYS).max())
    rsi14 = float(rsi(prices, 14).iloc[-1])

    items = [
        (
            "momentum",
            _scale(momentum, -0.30, 0.30),
            momentum,
            f"{momentum:+.1%} over the last {MOMENTUM_DAYS} trading days",
        ),
        (
            "trend",
            sum(signals) / 3 * 100.0,
            float(sum(signals)),
            f"{sum(signals)} of 3 trend signals are positive (price above its 50-day and "
            "200-day averages, 50-day above 200-day)",
        ),
        (
            "volatility",
            100.0 - _scale(vol, 0.10, 0.50),
            vol,
            f"{vol:.1%} annualised over the last {VOLATILITY_DAYS} days; calmer scores higher",
        ),
        (
            "drawdown",
            100.0 - _scale(drawdown, 0.0, 0.30),
            drawdown,
            f"{drawdown:.1%} below its 1-year high",
        ),
        (
            "rsi",
            100.0 - _scale(abs(rsi14 - 55.0), 0.0, 45.0),
            rsi14,
            f"RSI(14) is {rsi14:.0f}; the middle zone scores highest, extremes score lower",
        ),
    ]
    factors = [
        Factor(name, WEIGHTS[name], round(score, 1), round(value, 6), text)
        for name, score, value, text in items
    ]
    overall = round(sum(f.weight * f.score for f in factors), 1)
    return Scorecard(score=overall, label=label_for(overall), factors=factors)
