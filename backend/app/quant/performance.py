"""Portfolio performance from daily values and external cash flows.

Time-weighted return removes the effect of when money was added or taken out, so it measures
how the holdings performed rather than how well deposits were timed.

A flow on day t is a trade made that day: buys (with fees) are positive, sale proceeds negative.
Trades happen at that day's price, so the flow lands at the end of the day:
return_t = (value_t - flow_t) / value_{t-1} - 1. A purchase made at the closing price therefore
has no effect on the return, and fees show up as a small drag.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.quant.risk import TRADING_DAYS, max_drawdown

MIN_DAYS_FOR_ANNUALIZING = 60


@dataclass(frozen=True)
class Performance:
    values: pd.Series  # portfolio value per day, from the first day with any value
    net_invested: pd.Series  # cumulative flows
    twr_index: pd.Series  # growth of 1.0, time-weighted
    total_return: float
    annualized_return: float | None
    annualized_volatility: float | None
    max_drawdown: float


def time_weighted_index(values: pd.Series, flows: pd.Series) -> pd.Series:
    """Growth of 1.0 starting on the first day the portfolio has value.

    Days with no capital at the start (before the first purchase, or after everything was sold)
    contribute a return of zero.
    """
    values = values.astype(float)
    flows = flows.reindex(values.index).fillna(0.0).astype(float)
    previous = values.shift(1)
    safe = previous.where(previous > 1e-12)
    returns: pd.Series = ((values - flows) / safe - 1.0).fillna(0.0)
    returns.iloc[0] = 0.0
    return (1.0 + returns).cumprod()


def summarize(values: pd.Series, flows: pd.Series) -> Performance:
    funded = values[values > 0]
    if funded.empty:
        raise ValueError("The portfolio never had a value")
    start = funded.index[0]
    values = values.loc[start:]
    flows = flows.reindex(values.index).fillna(0.0)
    index = time_weighted_index(values, flows)
    daily = index.pct_change().dropna()
    total = float(index.iloc[-1] - 1.0)
    days = (values.index[-1] - values.index[0]).days
    annualized = (
        float((1.0 + total) ** (365.0 / days) - 1.0) if days >= MIN_DAYS_FOR_ANNUALIZING else None
    )
    volatility = (
        float(daily.std(ddof=1) * np.sqrt(TRADING_DAYS))
        if len(daily) >= 20 and daily.std(ddof=1) > 0
        else None
    )
    drawdown = max_drawdown(pd.Series(np.log1p(daily), index=daily.index)) if len(daily) else None
    return Performance(
        values=values,
        net_invested=flows.cumsum(),
        twr_index=index,
        total_return=total,
        annualized_return=annualized,
        annualized_volatility=volatility,
        max_drawdown=drawdown.depth if drawdown else 0.0,
    )
