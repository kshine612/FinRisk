# FinRisk user guide

FinRisk helps you look at risk and allocation across Indian and US equities and Indian and
international gold. **All market data is synthetic demo data**, so every result is labelled "Demo
data". It is a research tool, not investment advice.

To run it locally, see "Try the demo locally" in the [README](../README.md).

## 1. Sign in

Create an account on the sign-in page (or use the demo account `demo@example.com` /
`demo-password-123`). Portfolios are private to the account that created them.

## 2. Explore an asset

Open **Assets**, then pick an instrument. The page shows the price chart and, below it:

![An asset page](images/asset.png)

| Card | What it tells you |
| --- | --- |
| **Outlook score** | A 0-100 score from five visible parts: momentum (30%), trend (25%), calm volatility (15%), distance from the 1-year high (15%) and RSI balance (15%). It describes recent price behaviour; it is not a forecast. |
| **Price range forecast** | A cone of plausible prices for the next week to six months, from recent volatility. The card also shows how often past cones held the real price, so you can judge how much to trust it. |
| **Pattern detection** | Dated, rule-based signals: candlesticks (doji, hammer, shooting star, engulfing), golden and death crosses, 60-day breakouts and RSI extremes. |

## 3. Build a portfolio

1. **Portfolios**, then give it a name and a base currency (INR or USD) and press Create.
2. Open it and go to **Transactions**. Add buys and sells with a date, quantity, price and fees.
   Selling more than you hold is refused.
3. **Positions** shows average-cost holdings, realized and unrealized profit and loss, and values in
   your base currency. Cost in the base currency uses the exchange rate on each trade date, so it
   includes currency moves.

## 4. Understand it

### Performance

![Performance tab](images/performance.png)

Value over time against the money you put in, plus the **time-weighted return**, which ignores the
timing of deposits and withdrawals so it measures the holdings, not your timing.

### Risk and Optimize

**Risk** shows portfolio volatility, drawdown, value at risk, each holding's share of the risk and
the correlations between holdings. **Optimize** compares your current weights with minimum
variance, maximum Sharpe and risk parity allocations (long-only, with an optional cap per asset).
These are fitted to the past and are not guaranteed to work going forward.

### Stress test

![Stress test tab](images/stress.png)

Applies one-off shocks (an equity sell-off, a gold slump, a weaker rupee and so on) to today's
holdings, lets you try your own, and shows the worst 1-, 5- and 21-day stretches in the history.
The scenarios are assumptions, not predictions.

### Simulation

![Simulation tab](images/simulation.png)

Monte Carlo paths for the next 1 to 3 years: a fan of likely outcomes, the chance of ending lower
than today, the average loss in the worst 5% of cases and the typical drawdown. Pick how paths are
generated (resampling past days, or a normal model) and re-run with a new seed to see how stable
the answer is.

### Backtest

![Backtest tab](images/backtest.png)

Replays history with rebalancing every week, month or quarter. Each strategy chooses weights using
only the days before each rebalance, then holds them. You can set a look-back, trading costs and a
cap per asset. The "current weights" line uses today's holdings throughout, so it is a reference
rather than a fair contender.

## 5. Background jobs

Administrators (see `make-admin` in the README) also get a **Jobs** page, which lists the scheduled data ingestion and any other background runs with status,
attempt, duration and result or error.

![Jobs page](images/jobs.png)

## 6. Reading the numbers

- **Return and volatility** use daily data and a 252-day year.
- **Sharpe** assumes a 0% risk-free rate.
- **Value at risk and expected shortfall** are historical: the loss exceeded on 5% of days, and the
  average loss on those days.
- Analyses that need history say so (and refuse) rather than guess: most need at least 250 trading
  days.
- Past results do not predict future ones.
