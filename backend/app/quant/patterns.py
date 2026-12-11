"""Rule-based pattern detection on daily bars.

Every pattern is a plain, checkable rule (listed in PATTERNS). Detection looks only at the bar
itself and the bars before it, so a signal never uses the future. Patterns are descriptions of
what happened, not predictions.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.quant.indicators import rsi, sma

MIN_BARS = 60
BREAKOUT_DAYS = 60
TREND_DAYS = 5
TREND_MOVE = 0.02


@dataclass(frozen=True)
class PatternInfo:
    label: str
    kind: str  # candlestick, trend, momentum
    direction: str  # bullish, bearish, neutral
    description: str


PATTERNS: dict[str, PatternInfo] = {
    "doji": PatternInfo(
        "Doji",
        "candlestick",
        "neutral",
        "Open and close almost equal (body under 10% of the day's range): indecision.",
    ),
    "hammer": PatternInfo(
        "Hammer",
        "candlestick",
        "bullish",
        "Small body near the top with a long lower shadow after a 5-day fall of 2% or more.",
    ),
    "shooting_star": PatternInfo(
        "Shooting star",
        "candlestick",
        "bearish",
        "Small body near the bottom with a long upper shadow after a 5-day rise of 2% or more.",
    ),
    "bullish_engulfing": PatternInfo(
        "Bullish engulfing",
        "candlestick",
        "bullish",
        "A rising day whose body fully covers the previous falling day's body.",
    ),
    "bearish_engulfing": PatternInfo(
        "Bearish engulfing",
        "candlestick",
        "bearish",
        "A falling day whose body fully covers the previous rising day's body.",
    ),
    "golden_cross": PatternInfo(
        "Golden cross",
        "trend",
        "bullish",
        "The 50-day average crossed above the 200-day average.",
    ),
    "death_cross": PatternInfo(
        "Death cross",
        "trend",
        "bearish",
        "The 50-day average crossed below the 200-day average.",
    ),
    "breakout_high": PatternInfo(
        "60-day breakout",
        "trend",
        "bullish",
        "Closed above the highest close of the previous 60 trading days.",
    ),
    "breakdown_low": PatternInfo(
        "60-day breakdown",
        "trend",
        "bearish",
        "Closed below the lowest close of the previous 60 trading days.",
    ),
    "rsi_overbought": PatternInfo(
        "RSI overbought",
        "momentum",
        "bearish",
        "RSI(14) rose above 70: a strong run that may be stretched.",
    ),
    "rsi_oversold": PatternInfo(
        "RSI oversold",
        "momentum",
        "bullish",
        "RSI(14) fell below 30: a sharp drop that may be stretched.",
    ),
}


@dataclass(frozen=True)
class PatternHit:
    date: pd.Timestamp
    pattern: str
    close: float


def _crossed_above(fast: pd.Series, slow: pd.Series) -> pd.Series:
    return (fast > slow) & (fast.shift(1) <= slow.shift(1))


def pattern_signals(bars: pd.DataFrame) -> dict[str, pd.Series]:
    """Boolean series per pattern, True on the day the pattern completes.

    `bars` needs open, high, low and close columns on a common (adjusted) basis.
    """
    o, h, low, c = bars["open"], bars["high"], bars["low"], bars["close"]
    body = (c - o).abs()
    span = (h - low).where(h > low)
    upper = h - pd.concat([o, c], axis=1).max(axis=1)
    lower = pd.concat([o, c], axis=1).min(axis=1) - low
    prior_move = c.shift(1) / c.shift(1 + TREND_DAYS) - 1.0
    real_body = body > 0.1 * span
    prev_o, prev_c = o.shift(1), c.shift(1)

    sma50, sma200 = sma(c, 50), sma(c, 200)
    rsi14 = rsi(c, 14)
    prior_high = c.shift(1).rolling(BREAKOUT_DAYS).max()
    prior_low = c.shift(1).rolling(BREAKOUT_DAYS).min()

    signals = {
        "doji": body <= 0.1 * span,
        "hammer": real_body
        & (lower >= 2 * body)
        & (upper <= 0.1 * span)
        & (prior_move <= -TREND_MOVE),
        "shooting_star": real_body
        & (upper >= 2 * body)
        & (lower <= 0.1 * span)
        & (prior_move >= TREND_MOVE),
        "bullish_engulfing": (prev_c < prev_o)
        & (c > o)
        & (o <= prev_c)
        & (c >= prev_o)
        & (body > (prev_c - prev_o).abs()),
        "bearish_engulfing": (prev_c > prev_o)
        & (c < o)
        & (o >= prev_c)
        & (c <= prev_o)
        & (body > (prev_c - prev_o).abs()),
        "golden_cross": _crossed_above(sma50, sma200),
        "death_cross": _crossed_above(sma200, sma50),
        "breakout_high": c > prior_high,
        "breakdown_low": c < prior_low,
        "rsi_overbought": _crossed_above(rsi14, pd.Series(70.0, index=c.index)),
        "rsi_oversold": _crossed_above(pd.Series(30.0, index=c.index), rsi14),
    }
    return {name: s.fillna(False).astype(bool) for name, s in signals.items()}


def detect_patterns(bars: pd.DataFrame, *, last_n: int | None = None) -> list[PatternHit]:
    """Pattern hits, newest first. `last_n` keeps only hits within the last N bars."""
    if len(bars) < MIN_BARS:
        raise ValueError(f"Pattern detection needs at least {MIN_BARS} bars, got {len(bars)}")
    signals = pattern_signals(bars)
    start = 0 if last_n is None else max(0, len(bars) - last_n)
    hits: list[PatternHit] = []
    for position in range(len(bars) - 1, start - 1, -1):
        for name, series in signals.items():
            if bool(series.iloc[position]):
                hits.append(
                    PatternHit(
                        bars.index[position], name, float(np.asarray(bars["close"])[position])
                    )
                )
    return hits
