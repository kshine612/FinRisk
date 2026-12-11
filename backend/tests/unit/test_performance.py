import pandas as pd
import pytest

from app.quant.performance import summarize, time_weighted_index


def days(n: int) -> pd.DatetimeIndex:
    return pd.bdate_range("2024-01-01", periods=n)


def test_deposit_does_not_count_as_return() -> None:
    idx = days(4)
    values = pd.Series(
        [100.0, 110.0, 221.0, 243.1], index=idx
    )  # +10%, add 100 on day 3, +10%, +10%
    flows = pd.Series([100.0, 0.0, 100.0, 0.0], index=idx)
    index = time_weighted_index(values, flows)
    assert index.iloc[-1] == pytest.approx(1.331)  # three 10% days, not 2.54


def test_withdrawal_does_not_count_as_loss() -> None:
    idx = days(3)
    values = pd.Series([100.0, 60.0, 60.0], index=idx)  # grows to 110, sell 50, 60 left
    flows = pd.Series([100.0, -50.0, 0.0], index=idx)
    assert time_weighted_index(values, flows).iloc[-1] == pytest.approx(1.10)


def test_days_without_capital_are_flat_and_start_is_first_value() -> None:
    idx = days(5)
    values = pd.Series([0.0, 0.0, 100.0, 105.0, 0.0], index=idx)
    flows = pd.Series([0.0, 0.0, 100.0, 0.0, -105.0], index=idx)
    result = summarize(values, flows)
    assert result.values.index[0] == idx[2]
    assert result.total_return == pytest.approx(0.05)
    assert result.net_invested.iloc[-1] == pytest.approx(-5.0)  # took out 5 more than put in


def test_summary_metrics() -> None:
    idx = days(300)
    values = pd.Series([100.0 * (1.001**i) for i in range(300)], index=idx)
    flows = pd.Series(0.0, index=idx)
    flows.iloc[0] = 100.0
    result = summarize(values, flows)
    assert result.total_return == pytest.approx(1.001**299 - 1)
    assert (
        result.annualized_return is not None
        and result.annualized_return > result.total_return * 0.5
    )
    assert result.max_drawdown == pytest.approx(0.0)


def test_short_history_has_no_annualized_figures() -> None:
    idx = days(10)
    values = pd.Series(range(100, 110), index=idx, dtype=float)
    flows = pd.Series(0.0, index=idx)
    flows.iloc[0] = 100.0
    result = summarize(values, flows)
    assert result.annualized_return is None and result.annualized_volatility is None


def test_never_funded_is_an_error() -> None:
    idx = days(3)
    with pytest.raises(ValueError):
        summarize(pd.Series(0.0, index=idx), pd.Series(0.0, index=idx))
