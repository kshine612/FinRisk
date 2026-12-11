import numpy as np
import pandas as pd
import pytest

from app.quant.patterns import MIN_BARS, PATTERNS, detect_patterns, pattern_signals


def bars(rows: list[tuple[float, float, float, float]], pad: int = 70) -> pd.DataFrame:
    """OHLC rows preceded by `pad` flat-ish bars so rolling windows are filled."""
    base = [(100.0, 100.5, 99.5, 100.0)] * pad
    data = np.array(base + rows)
    index = pd.bdate_range("2024-01-01", periods=len(data))
    return pd.DataFrame(data, columns=["open", "high", "low", "close"], index=index)


def fired(frame: pd.DataFrame, name: str) -> list[int]:
    return [i for i, v in enumerate(pattern_signals(frame)[name]) if v]


def test_doji() -> None:
    frame = bars([(100.0, 103.0, 97.0, 100.2)])
    assert len(frame) - 1 in fired(frame, "doji")


def test_hammer_needs_a_prior_fall() -> None:
    fall = [(100 - i, 100.5 - i, 99.5 - i, 100 - i) for i in range(1, 7)]  # 94 by the end
    hammer = (94.0, 94.7, 90.0, 94.6)  # small body on top, long lower shadow
    assert len(fall) + 70 in fired(bars([*fall, hammer]), "hammer")
    assert fired(bars([hammer]), "hammer") == []  # no fall before it


def test_shooting_star_needs_a_prior_rise() -> None:
    rise = [(100 + i, 100.5 + i, 99.5 + i, 100 + i) for i in range(1, 7)]
    star = (106.0, 110.0, 105.95, 106.6)
    frame = bars([*rise, star])
    assert len(frame) - 1 in fired(frame, "shooting_star")


def test_engulfing_pair() -> None:
    bull = bars([(102.0, 102.5, 99.5, 100.0), (99.5, 104.0, 99.0, 103.0)])
    assert len(bull) - 1 in fired(bull, "bullish_engulfing")
    bear = bars([(100.0, 102.5, 99.5, 102.0), (102.5, 103.0, 98.0, 99.0)])
    assert len(bear) - 1 in fired(bear, "bearish_engulfing")
    small = bars([(102.0, 102.5, 99.5, 100.0), (100.2, 101.0, 100.0, 100.8)])
    assert fired(small, "bullish_engulfing") == []


def test_breakout_and_breakdown_use_only_prior_closes() -> None:
    up = bars([(100.0, 106.0, 100.0, 105.0)])
    assert len(up) - 1 in fired(up, "breakout_high")
    down = bars([(100.0, 100.0, 94.0, 95.0)])
    assert len(down) - 1 in fired(down, "breakdown_low")


def test_crosses_and_rsi() -> None:
    n = 400
    close = np.concatenate([np.linspace(200, 100, 200), np.linspace(100, 220, 200)])
    index = pd.bdate_range("2023-01-02", periods=n)
    frame = pd.DataFrame(
        {"open": close, "high": close + 1, "low": close - 1, "close": close}, index=index
    )
    signals = pattern_signals(frame)
    assert signals["golden_cross"].sum() == 1
    assert signals["death_cross"].sum() == 0  # the death cross happens before 200 bars exist
    assert signals["rsi_overbought"].sum() >= 1  # the steady climb pushes RSI past 70


def test_no_lookahead() -> None:
    rng = np.random.default_rng(5)
    c = 100 + np.cumsum(rng.normal(0, 1, 300))
    index = pd.bdate_range("2023-01-02", periods=300)
    frame = pd.DataFrame(
        {"open": c + rng.normal(0, 0.3, 300), "high": c + 1, "low": c - 1, "close": c}, index=index
    )
    full = pattern_signals(frame)
    cut = pattern_signals(frame.iloc[:200])
    for name in PATTERNS:
        assert full[name].iloc[:200].tolist() == cut[name].tolist(), name


def test_detect_orders_newest_first_and_limits_window() -> None:
    frame = bars([(100.0, 103.0, 97.0, 100.2), (100.0, 106.0, 100.0, 105.0)])
    hits = detect_patterns(frame, last_n=2)
    assert [h.date for h in hits] == sorted((h.date for h in hits), reverse=True)
    assert {h.pattern for h in hits} >= {"doji", "breakout_high"}
    assert all(h.date >= frame.index[-2] for h in hits)


def test_too_few_bars() -> None:
    with pytest.raises(ValueError):
        detect_patterns(bars([], pad=MIN_BARS - 1))


def test_rsi_oversold_after_a_rise_then_a_fall() -> None:
    close = np.concatenate([np.linspace(100, 150, 100), np.linspace(150, 100, 100)])
    index = pd.bdate_range("2023-01-02", periods=200)
    columns = {"open": close, "high": close + 1, "low": close - 1, "close": close}
    signals = pattern_signals(pd.DataFrame(columns, index=index))
    assert signals["rsi_oversold"].sum() >= 1
