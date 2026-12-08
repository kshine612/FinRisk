"""Technical indicators on pandas series. Warm-up periods are NaN, never zero.

RSI and ATR use Wilder's smoothing, seeded with a simple average of the first `period`
values. EMA-based indicators (EMA, MACD) are seeded from the first observation, which is the
common charting-library convention.
"""

import numpy as np
import pandas as pd


def sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window, min_periods=window).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def _wilder(series: pd.Series, period: int) -> pd.Series:
    """Wilder's smoothing: SMA seed, then avg = (previous * (n - 1) + value) / n."""
    values = series.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) == 0:
        return pd.Series(out, index=series.index)
    start = int(valid[0])
    seed_end = start + period
    if seed_end > len(values):
        return pd.Series(out, index=series.index)
    out[seed_end - 1] = values[start:seed_end].mean()
    for i in range(seed_end, len(values)):
        out[i] = (out[i - 1] * (period - 1) + values[i]) / period
    return pd.Series(out, index=series.index)


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    avg_gain = _wilder(delta.clip(lower=0), period)
    avg_loss = _wilder((-delta).clip(lower=0), period)
    with np.errstate(divide="ignore", invalid="ignore"):
        relative_strength = avg_gain / avg_loss
        values = 100 - 100 / (1 + relative_strength)
    # No losses: fully overbought, unless there were no gains either (a flat series).
    values = values.where(avg_loss != 0, np.where(avg_gain > 0, 100.0, 50.0))
    return values.where(avg_gain.notna() & avg_loss.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    signal_line = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": signal_line, "histogram": line - signal_line})


def bollinger_bands(close: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    """Middle band is the SMA; bands sit `num_std` population standard deviations away."""
    middle = sma(close, window)
    deviation = close.rolling(window, min_periods=window).std(ddof=0)
    return pd.DataFrame(
        {
            "middle": middle,
            "upper": middle + num_std * deviation,
            "lower": middle - num_std * deviation,
        }
    )


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    previous_close = close.shift()
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()], axis=1
    ).max(axis=1)
    return _wilder(true_range, period)
