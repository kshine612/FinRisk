import numpy as np
import pandas as pd
import pytest

from app.quant.risk import InsufficientDataError
from app.quant.scorecard import WEIGHTS, label_for, score_prices


def series(daily: float, n: int = 400, noise: float = 0.0, seed: int = 1) -> pd.Series:
    rng = np.random.default_rng(seed)
    steps = daily + rng.normal(0, noise, n)
    prices = 100 * np.exp(np.cumsum(steps))
    return pd.Series(prices, index=pd.bdate_range("2023-01-02", periods=n))


def test_weights_sum_to_one() -> None:
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_steady_uptrend_scores_higher_than_steady_downtrend() -> None:
    up = score_prices(series(0.001, noise=0.004))
    down = score_prices(series(-0.001, noise=0.004))
    assert up.score > down.score
    assert up.score >= 55
    assert down.score < 40


def test_overall_is_weighted_average_of_factors_in_range() -> None:
    card = score_prices(series(0.0005, noise=0.01))
    assert {f.name for f in card.factors} == set(WEIGHTS)
    assert all(0 <= f.score <= 100 for f in card.factors)
    assert card.score == pytest.approx(sum(f.weight * f.score for f in card.factors), abs=0.1)
    assert card.label == label_for(card.score)


def test_trend_factor_counts_signals() -> None:
    card = score_prices(series(0.001, noise=0.002))
    trend = next(f for f in card.factors if f.name == "trend")
    assert trend.value == 3 and trend.score == 100


def test_calmer_series_scores_better_on_volatility() -> None:
    calm = score_prices(series(0.0003, noise=0.003))
    wild = score_prices(series(0.0003, noise=0.03))
    pick = lambda card: next(f for f in card.factors if f.name == "volatility").score  # noqa: E731
    assert pick(calm) > pick(wild)


def test_labels_cover_the_range() -> None:
    assert [label_for(s) for s in (90, 60, 45, 30, 10)] == [
        "Strong", "Positive", "Neutral", "Weak", "Poor",
    ]  # fmt: skip


def test_short_history_is_rejected() -> None:
    with pytest.raises(InsufficientDataError):
        score_prices(series(0.001, n=200))
