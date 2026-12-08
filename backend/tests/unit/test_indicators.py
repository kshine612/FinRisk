import math

import numpy as np
import pandas as pd
import pytest

from app.quant.indicators import atr, bollinger_bands, ema, macd, rsi, sma


def series(values: list[float]) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=len(values)), dtype=float)


def random_walk(n: int = 120, seed: int = 7) -> pd.Series:
    steps = np.random.default_rng(seed).normal(0, 1, n)
    return series(list(100 + np.cumsum(steps)))


def test_sma_has_a_nan_warm_up_and_correct_values() -> None:
    out = sma(series([1, 2, 3, 4, 5]), 3)
    assert out.isna().tolist() == [True, True, False, False, False]
    assert out.iloc[2:].tolist() == [2, 3, 4]


def test_ema_follows_the_recursion() -> None:
    close = random_walk(40)
    span = 5
    alpha = 2 / (span + 1)
    expected = [close.iloc[0]]
    for price in close.iloc[1:]:
        expected.append(alpha * price + (1 - alpha) * expected[-1])
    out = ema(close, span)
    assert out.iloc[:4].isna().all()
    assert out.iloc[4:].to_numpy() == pytest.approx(expected[4:])


def test_ema_of_a_constant_is_that_constant() -> None:
    assert ema(series([50.0] * 30), 12).dropna().eq(50.0).all()


def reference_rsi(closes: list[float], period: int) -> list[float]:
    changes = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    gains = [max(c, 0.0) for c in changes]
    losses = [max(-c, 0.0) for c in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    out = [100 - 100 / (1 + avg_gain / avg_loss)]
    for gain, loss in zip(gains[period:], losses[period:], strict=True):
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out.append(100 - 100 / (1 + avg_gain / avg_loss))
    return out


def test_rsi_matches_an_independent_wilder_implementation() -> None:
    close = random_walk(80)
    out = rsi(close, 14)
    assert out.iloc[:14].isna().all()  # first RSI needs 14 changes, so it lands on bar 15
    assert out.iloc[14:].to_numpy() == pytest.approx(reference_rsi(list(close), 14))
    assert out.dropna().between(0, 100).all()


def test_rsi_extremes() -> None:
    rising = series([float(i) for i in range(1, 40)])
    falling = series([float(i) for i in range(40, 1, -1)])
    flat = series([10.0] * 40)
    assert rsi(rising).dropna().eq(100).all()
    assert rsi(falling).dropna().eq(0).all()
    assert rsi(flat).dropna().eq(50).all()


def test_macd_components_are_consistent() -> None:
    close = random_walk(100)
    out = macd(close)
    assert list(out.columns) == ["macd", "signal", "histogram"]
    both = out.dropna()
    assert both["histogram"].to_numpy() == pytest.approx((both["macd"] - both["signal"]).to_numpy())
    expected_line = (ema(close, 12) - ema(close, 26)).dropna()
    assert out["macd"].dropna().to_numpy() == pytest.approx(expected_line.to_numpy())
    assert out["macd"].first_valid_index() == close.index[25]
    assert out["signal"].first_valid_index() == close.index[25 + 8]


def test_macd_of_a_constant_is_zero() -> None:
    assert macd(series([20.0] * 60)).dropna().abs().max().max() == pytest.approx(0.0)


def test_bollinger_known_values() -> None:
    out = bollinger_bands(series([1, 2, 3, 4, 5]), window=5, num_std=2)
    last = out.iloc[-1]
    assert last["middle"] == 3
    assert last["upper"] == pytest.approx(3 + 2 * math.sqrt(2))  # population std of 1..5
    assert last["lower"] == pytest.approx(3 - 2 * math.sqrt(2))
    assert out.iloc[:-1].isna().all().all()


def test_bollinger_bands_collapse_on_a_constant() -> None:
    out = bollinger_bands(series([7.0] * 25)).dropna()
    assert (out["upper"] == out["middle"]).all()
    assert (out["lower"] == out["middle"]).all()


def test_atr_matches_an_independent_wilder_implementation() -> None:
    close = random_walk(60)
    high, low = close + 1.5, close - 1.0
    period = 14
    true_ranges = [high.iloc[0] - low.iloc[0]]
    for i in range(1, len(close)):
        prev = close.iloc[i - 1]
        true_ranges.append(
            max(high.iloc[i] - low.iloc[i], abs(high.iloc[i] - prev), abs(low.iloc[i] - prev))
        )
    expected = [sum(true_ranges[:period]) / period]
    for value in true_ranges[period:]:
        expected.append((expected[-1] * (period - 1) + value) / period)
    out = atr(high, low, close, period)
    assert out.iloc[: period - 1].isna().all()
    assert out.iloc[period - 1 :].to_numpy() == pytest.approx(expected)


def test_indicators_keep_the_input_index() -> None:
    close = random_walk(50)
    for result in (sma(close, 5), ema(close, 5), rsi(close), macd(close), bollinger_bands(close)):
        assert result.index.equals(close.index)
