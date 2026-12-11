import math
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.core.fx import fx_to_base
from app.core.ports import PriceHistory, PriceHistorySource
from app.modules.portfolio import positions as ledger
from app.modules.portfolio.models import Portfolio, Transaction
from app.modules.portfolio.schemas import (
    AllocationOut,
    BacktestOut,
    BacktestStrategyOut,
    BandPointOut,
    CurvePointOut,
    HistoricalWindowOut,
    MaxDrawdownOut,
    OptimizationOut,
    PerformanceOut,
    PerformancePointOut,
    PortfolioCreate,
    PortfolioRiskOut,
    PortfolioStats,
    PortfolioSummary,
    PositionImpactOut,
    PositionOut,
    RiskContributionOut,
    ScenarioOut,
    SimulationOut,
    StressOut,
    StressRequest,
    TransactionCreate,
)
from app.quant import backtest, performance, risk, simulation, stress
from app.quant import portfolio as quant_portfolio
from app.quant.returns import convert_prices, log_returns


def _finite(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


@dataclass
class _Holding:
    position: ledger.Position
    history: PriceHistory
    last_price: float | None
    last_price_date: pd.Timestamp | None
    value_native: float | None
    value_base: float | None


HISTORICAL_HORIZONS = (1, 5, 21)
STANDARD_SCENARIOS = [
    stress.Shock("Equity sell-off", "Equities fall 20%; gold unchanged", equity=-0.20),
    stress.Shock("Severe crash", "Equities fall 35% while gold gains 5%", equity=-0.35, gold=0.05),
    stress.Shock("Gold rally", "Gold rises 15%", gold=0.15),
    stress.Shock("Gold slump", "Gold falls 15%", gold=-0.15),
    stress.Shock(
        "Base currency weakens 5%",
        "Foreign-currency assets are worth 5% more in the base currency",
        fx=0.05,
    ),
    stress.Shock(
        "Base currency strengthens 5%",
        "Foreign-currency assets are worth 5% less in the base currency",
        fx=-0.05,
    ),
    stress.Shock(
        "Stagflation",
        "Equities fall 15%, gold gains 10%, foreign currencies gain 3%",
        equity=-0.15,
        gold=0.10,
        fx=0.03,
    ),  # fmt: skip
]


@dataclass
class _Basis:
    """What risk-style calculations share: weights, aligned returns and the holdings behind them."""

    weights: pd.Series  # current weights by label
    returns: pd.DataFrame  # base-currency log returns on dates every holding has a price
    labels: dict[str, uuid.UUID]
    synthetic: bool
    notes: list[str]
    holdings: dict[str, _Holding]
    total_value: float


@dataclass
class _Ledger:
    positions: dict[uuid.UUID, ledger.Position]
    histories: dict[uuid.UUID, PriceHistory]
    fx: dict[str, pd.Series]
    rate_fallback: bool


class PortfolioService:
    def __init__(self, db: Session, history: PriceHistorySource, user_id: uuid.UUID) -> None:
        self._db = db
        self._history = history
        self._user_id = user_id

    # ----- portfolios and ledger -------------------------------------------------------------

    def create_portfolio(self, data: PortfolioCreate) -> Portfolio:
        portfolio = Portfolio(
            user_id=self._user_id, name=data.name.strip(), base_currency=data.base_currency
        )
        self._db.add(portfolio)
        try:
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError(
                "You already have a portfolio with this name", code="portfolio_exists"
            ) from exc
        return portfolio

    def list_portfolios(self) -> list[Portfolio]:
        stmt = (
            select(Portfolio)
            .where(Portfolio.user_id == self._user_id)
            .order_by(Portfolio.created_at, Portfolio.name)
        )
        return list(self._db.scalars(stmt))

    def get_portfolio(self, portfolio_id: uuid.UUID) -> Portfolio:
        portfolio = self._db.get(Portfolio, portfolio_id)
        if portfolio is None or portfolio.user_id != self._user_id:
            raise NotFoundError("Portfolio not found", code="portfolio_not_found")
        return portfolio

    def delete_portfolio(self, portfolio_id: uuid.UUID) -> None:
        portfolio = self.get_portfolio(portfolio_id)
        self._db.execute(delete(Transaction).where(Transaction.portfolio_id == portfolio.id))
        self._db.delete(portfolio)
        self._db.commit()

    def _transactions(self, portfolio_id: uuid.UUID) -> list[Transaction]:
        stmt = (
            select(Transaction)
            .where(Transaction.portfolio_id == portfolio_id)
            .order_by(Transaction.trade_date, Transaction.created_at, Transaction.id)
        )
        return list(self._db.scalars(stmt))

    def list_transactions(self, portfolio_id: uuid.UUID) -> list[Transaction]:
        return self._transactions(self.get_portfolio(portfolio_id).id)

    @staticmethod
    def _entry(t: Transaction | TransactionCreate) -> ledger.Entry:
        return ledger.Entry(t.asset_id, t.side, t.trade_date, t.quantity, t.price, t.fees)

    def add_transaction(self, portfolio_id: uuid.UUID, data: TransactionCreate) -> Transaction:
        portfolio = self.get_portfolio(portfolio_id)
        if data.trade_date > datetime.now(UTC).date():
            raise UnprocessableError("trade_date is in the future", code="future_trade_date")
        # Raises NotFoundError("asset_not_found") for an unknown asset; the one-day range keeps
        # the check cheap.
        self._history.history(data.asset_id, start=data.trade_date, end=data.trade_date)

        entries = [self._entry(t) for t in self._transactions(portfolio.id)]
        entries.append(self._entry(data))
        try:
            ledger.compute_positions(entries)
        except ledger.InsufficientPositionError as exc:
            raise UnprocessableError(
                str(exc),
                code="insufficient_position",
                details={"held": str(exc.held), "selling": str(exc.selling)},
            ) from exc

        transaction = Transaction(portfolio_id=portfolio.id, **data.model_dump())
        self._db.add(transaction)
        self._db.commit()
        return transaction

    # ----- valuation -------------------------------------------------------------------------

    def _rate_on(self, series: pd.Series, day: date) -> tuple[float, bool]:
        """Rate on `day`, or the closest earlier one. Falls back to the earliest stored rate
        when the trade predates the data; the flag says whether that happened."""
        usable = series[series.index <= pd.Timestamp(day)]
        if usable.empty:
            return float(series.iloc[0]), True
        return float(usable.iloc[-1]), False

    def _ledger(self, portfolio: Portfolio) -> _Ledger:
        transactions = self._transactions(portfolio.id)
        histories: dict[uuid.UUID, PriceHistory] = {}
        fx: dict[str, pd.Series] = {}
        fallback = False
        entries: list[ledger.Entry] = []
        for t in transactions:
            if t.asset_id not in histories:
                histories[t.asset_id] = self._history.history(t.asset_id)
            currency = histories[t.asset_id].currency
            rate = 1.0
            if currency != portfolio.base_currency:
                if currency not in fx:
                    fx[currency] = fx_to_base(self._history, currency, portfolio.base_currency)
                rate, used_fallback = self._rate_on(fx[currency], t.trade_date)
                fallback = fallback or used_fallback
            entries.append(
                ledger.Entry(
                    t.asset_id,
                    t.side,
                    t.trade_date,
                    t.quantity,
                    t.price,
                    t.fees,
                    Decimal(str(rate)),
                )  # fmt: skip
            )
        return _Ledger(ledger.compute_positions(entries), histories, fx, fallback)

    def _holdings(self, portfolio: Portfolio, book: _Ledger | None = None) -> list[_Holding]:
        book = book or self._ledger(portfolio)
        open_positions = [p for p in book.positions.values() if p.quantity > 0]
        holdings: list[_Holding] = []
        for position in sorted(open_positions, key=lambda p: str(p.asset_id)):
            history = book.histories[position.asset_id]
            last_price: float | None = None
            last_date: pd.Timestamp | None = None
            value_native: float | None = None
            value_base: float | None = None
            if not history.frame.empty:
                last_price = float(history.frame["close"].iloc[-1])
                last_date = pd.Timestamp(history.frame.index[-1])
                value_native = last_price * float(position.quantity)
                value_base = value_native
                if history.currency != portfolio.base_currency:
                    rate, _ = self._rate_on(book.fx[history.currency], last_date.date())
                    value_base = value_native * rate
            holdings.append(
                _Holding(position, history, last_price, last_date, value_native, value_base)
            )
        return holdings

    def summary(self, portfolio_id: uuid.UUID) -> PortfolioSummary:
        portfolio = self.get_portfolio(portfolio_id)
        book = self._ledger(portfolio)
        holdings = self._holdings(portfolio, book)
        total = sum(h.value_base for h in holdings if h.value_base is not None)
        priced = [h for h in holdings if h.value_base is not None]
        cost_base = sum(float(h.position.cost_basis_base) for h in holdings)
        unrealized_base = sum(
            h.value_base - float(h.position.cost_basis_base)
            for h in holdings
            if h.value_base is not None
        )
        notes = [
            "Average cost method. Cost basis and P&L in the base currency use the exchange rate "
            "on each trade date, so they include currency moves; the asset-currency columns "
            "exclude them. Current values use the latest stored rate.",
        ]
        if book.rate_fallback:
            notes.append(
                "Some trades are dated before the first stored exchange rate; the earliest "
                "stored rate was used for them."
            )
        if len(priced) < len(holdings):
            notes.append("Some positions have no price data and are left out of the totals.")
        if any(h.history.synthetic for h in holdings):
            notes.append("Prices come from a synthetic demo source: not real market values.")
        out = [
            PositionOut(
                asset_id=h.position.asset_id,
                symbol=h.history.symbol,
                currency=h.history.currency,
                quantity=h.position.quantity,
                average_cost=h.position.average_cost or Decimal("0"),
                cost_basis=h.position.cost_basis,
                realized_pnl=h.position.realized_pnl,
                last_price=h.last_price,
                last_price_date=h.last_price_date.date() if h.last_price_date is not None else None,
                market_value=h.value_native,
                unrealized_pnl=(
                    h.value_native - float(h.position.cost_basis)
                    if h.value_native is not None
                    else None
                ),
                market_value_base=h.value_base,
                cost_basis_base=float(h.position.cost_basis_base),
                unrealized_pnl_base=(
                    h.value_base - float(h.position.cost_basis_base)
                    if h.value_base is not None
                    else None
                ),
                realized_pnl_base=float(h.position.realized_pnl_base),
                weight=(h.value_base / total if h.value_base is not None and total > 0 else None),
                synthetic_data=h.history.synthetic,
            )
            for h in holdings
        ]
        return PortfolioSummary(
            portfolio_id=portfolio.id,
            base_currency=portfolio.base_currency,
            total_market_value_base=total,
            total_cost_basis_base=cost_base,
            total_unrealized_pnl_base=unrealized_base,
            total_realized_pnl_base=sum(
                float(p.realized_pnl_base) for p in book.positions.values()
            ),
            positions=out,
            notes=notes,
        )

    # ----- risk and optimization -------------------------------------------------------------

    def _weights_and_returns(self, portfolio: Portfolio, window: int) -> _Basis:
        """Current weights (by label) and base-currency log returns on common dates."""
        holdings = self._holdings(portfolio)
        if not holdings:
            raise UnprocessableError("The portfolio has no open positions", code="empty_portfolio")
        if any(h.value_base is None for h in holdings):
            raise UnprocessableError("Some positions have no price data", code="no_price_data")
        total = sum(h.value_base for h in holdings if h.value_base is not None)

        labels: dict[str, uuid.UUID] = {}
        values: dict[str, float] = {}
        series: dict[str, pd.Series] = {}
        for h in holdings:
            label = h.history.symbol
            if label in labels:
                label = f"{label}#{str(h.position.asset_id)[:8]}"
            labels[label] = h.position.asset_id
            values[label] = h.value_base or 0.0
            prices = h.history.frame["adjusted_close"]
            if h.history.currency != portfolio.base_currency:
                fx = fx_to_base(self._history, h.history.currency, portfolio.base_currency)
                prices = convert_prices(prices, fx)
            series[label] = prices

        aligned = pd.concat(series, axis=1, join="inner")
        returns = pd.concat({c: log_returns(aligned[c]) for c in aligned.columns}, axis=1)
        try:
            risk.ensure_observations(returns.iloc[:, 0], window)
        except risk.InsufficientDataError as exc:
            raise UnprocessableError(
                f"Not enough shared history: {exc.available} daily returns on dates where every "
                f"holding has a price, {exc.required} needed for this window",
                code="insufficient_data",
                details={"available": exc.available, "required": exc.required},
            ) from exc
        returns = returns.tail(window)
        weights = pd.Series({k: v / total for k, v in values.items()})
        synthetic = any(h.history.synthetic for h in holdings)
        notes = [
            f"Historical simulation on {window} daily returns of the portfolio's current weights "
            f"held constant (rebalanced daily), measured in {portfolio.base_currency}.",
        ]
        if synthetic:
            notes.append("Prices come from a synthetic demo source: not real market risk.")
        by_label = {
            label: next(h for h in holdings if h.position.asset_id == asset_id)
            for label, asset_id in labels.items()
        }
        return _Basis(weights, returns, labels, synthetic, notes, by_label, float(total))

    def risk(
        self,
        portfolio_id: uuid.UUID,
        *,
        window: int,
        confidence: float,
        risk_free_rate: float,
    ) -> PortfolioRiskOut:
        portfolio = self.get_portfolio(portfolio_id)
        basis = self._weights_and_returns(portfolio, window)
        weights, returns, labels = basis.weights, basis.returns, basis.labels
        synthetic, notes = basis.synthetic, basis.notes
        series = quant_portfolio.portfolio_log_returns(returns, weights)
        drawdown = risk.max_drawdown(series)
        shares = quant_portfolio.risk_contributions(returns, weights)
        correlation = returns.corr()
        return PortfolioRiskOut(
            portfolio_id=portfolio.id,
            currency=portfolio.base_currency,
            window=window,
            observations=len(series),
            start_date=series.index[0].date(),
            end_date=series.index[-1].date(),
            synthetic_data=synthetic,
            confidence=confidence,
            risk_free_rate=risk_free_rate,
            annualized_return=risk.annualized_return(series),
            annualized_volatility=risk.annualized_volatility(series),
            sharpe_ratio=_finite(risk.sharpe_ratio(series, risk_free_rate)),
            sortino_ratio=_finite(risk.sortino_ratio(series, risk_free_rate)),
            max_drawdown=MaxDrawdownOut(
                depth=drawdown.depth,
                peak_date=drawdown.peak_date.date() if drawdown.peak_date is not None else None,
                trough_date=(
                    drawdown.trough_date.date() if drawdown.trough_date is not None else None
                ),
            ),
            value_at_risk_1d=risk.historical_var(series, confidence),
            expected_shortfall_1d=risk.historical_cvar(series, confidence),
            contributions=[
                RiskContributionOut(
                    asset_id=labels[label],
                    symbol=label,
                    weight=float(weights[label]),
                    risk_share=float(shares[label]),
                )
                for label in weights.index
            ],
            correlations={
                row: {col: _finite(float(correlation.loc[row, col])) for col in correlation.columns}
                for row in correlation.index
            },
            notes=notes,
        )

    @staticmethod
    def _stats(returns: pd.DataFrame, weights: pd.Series, risk_free_rate: float) -> PortfolioStats:
        series = quant_portfolio.portfolio_log_returns(returns, weights)
        return PortfolioStats(
            annualized_return=risk.annualized_return(series),
            annualized_volatility=risk.annualized_volatility(series),
            sharpe_ratio=_finite(risk.sharpe_ratio(series, risk_free_rate)),
        )

    def optimize(
        self,
        portfolio_id: uuid.UUID,
        *,
        objective: quant_portfolio.Objective,
        window: int,
        max_weight: float,
        risk_free_rate: float,
    ) -> OptimizationOut:
        portfolio = self.get_portfolio(portfolio_id)
        basis = self._weights_and_returns(portfolio, window)
        weights, returns, labels = basis.weights, basis.returns, basis.labels
        synthetic, notes = basis.synthetic, basis.notes
        if len(weights) < 2:
            raise UnprocessableError(
                "Optimization needs at least two open positions", code="not_enough_assets"
            )
        try:
            result = quant_portfolio.optimize_weights(
                returns, objective, max_weight=max_weight, risk_free_rate=risk_free_rate
            )
        except quant_portfolio.OptimizationError as exc:
            raise UnprocessableError(str(exc), code="optimization_failed") from exc
        target = result.weights
        notes.append(
            "Long-only, fully invested. Expected returns and covariance come from the same "
            "window the result is measured on, so the target is in-sample: it shows what would "
            "have worked best, not a forecast, and it ignores trading costs and taxes."
        )
        return OptimizationOut(
            portfolio_id=portfolio.id,
            objective=objective,
            currency=portfolio.base_currency,
            window=window,
            observations=len(returns),
            max_weight=max_weight,
            risk_free_rate=risk_free_rate,
            converged=result.converged,
            synthetic_data=synthetic,
            allocations=[
                AllocationOut(
                    asset_id=labels[label],
                    symbol=label,
                    current_weight=float(weights[label]),
                    target_weight=float(target[label]),
                )
                for label in weights.index
            ],
            current=self._stats(returns, weights, risk_free_rate),
            target=self._stats(returns, target, risk_free_rate),
            notes=notes,
        )

    # ----- stress testing and simulation -----------------------------------------------------

    def stress(self, portfolio_id: uuid.UUID, request: StressRequest) -> StressOut:
        portfolio = self.get_portfolio(portfolio_id)
        basis = self._weights_and_returns(portfolio, request.window)
        weights, returns, labels = basis.weights, basis.returns, basis.labels
        synthetic, notes, by_label, total = (
            basis.synthetic, basis.notes, basis.holdings, basis.total_value,
        )  # fmt: skip
        exposures = [
            stress.Exposure(
                label,
                by_label[label].history.asset_class,
                by_label[label].history.currency,
                by_label[label].value_base or 0.0,
            )  # fmt: skip
            for label in weights.index
        ]
        shocks = [(s, False) for s in (STANDARD_SCENARIOS if request.include_standard else [])]
        shocks += [
            (stress.Shock(c.name, "Custom scenario", c.equity, c.gold, c.fx), True)
            for c in request.scenarios
        ]
        scenarios: list[ScenarioOut] = []
        for shock, custom in shocks:
            impact = stress.apply_shock(exposures, shock, portfolio.base_currency)
            scenarios.append(
                ScenarioOut(
                    name=shock.name,
                    description=shock.description,
                    custom=custom,
                    equity=shock.equity,
                    gold=shock.gold,
                    fx=shock.fx,
                    change_base=impact.change_base,
                    change_pct=impact.change_pct,
                    value_after_base=total + impact.change_base,
                    positions=[
                        PositionImpactOut(
                            asset_id=labels[p.key],
                            symbol=p.key,
                            change_base=p.change_base,
                            change_pct=p.change_pct,
                        )  # fmt: skip
                        for p in impact.positions
                    ],
                )
            )
        series = quant_portfolio.portfolio_log_returns(returns, weights)
        historical = [
            HistoricalWindowOut(
                horizon_days=w.horizon,
                worst_return=w.simple_return,
                change_base=w.simple_return * total,
                start_date=w.start_date,
                end_date=w.end_date,
            )  # fmt: skip
            for w in stress.worst_windows(series, HISTORICAL_HORIZONS)
        ]
        notes.append(
            "Hypothetical scenarios are assumptions, not forecasts: each applies a one-off price "
            "change to every asset of that class at once. The historical rows replay the worst "
            "windows in the sample on today's weights; the future can be worse."
        )
        return StressOut(
            portfolio_id=portfolio.id,
            currency=portfolio.base_currency,
            total_value_base=total,
            window=request.window,
            observations=len(returns),
            synthetic_data=synthetic,
            scenarios=scenarios,
            historical=historical,
            notes=notes,
        )

    def simulate(
        self,
        portfolio_id: uuid.UUID,
        *,
        horizon: int,
        paths: int,
        method: simulation.Method,
        seed: int,
        window: int,
    ) -> SimulationOut:
        portfolio = self.get_portfolio(portfolio_id)
        basis = self._weights_and_returns(portfolio, window)
        weights, returns, total = basis.weights, basis.returns, basis.total_value
        synthetic, notes = basis.synthetic, basis.notes
        result = simulation.simulate_portfolio(
            returns, weights, horizon=horizon, paths=paths, method=method, seed=seed
        )
        notes.append(
            f"{paths:,} simulated paths of {horizon} trading days "
            + (
                "resampled from historical days (keeps correlations and fat tails, treats days as "
                "independent)."
                if method == "bootstrap"
                else "drawn from a normal distribution fitted to the history (understates extreme "
                "days)."
            )
            + " Results are illustrative, not a forecast. The seed makes them repeatable."
        )
        return SimulationOut(
            portfolio_id=portfolio.id,
            currency=portfolio.base_currency,
            start_value_base=total,
            horizon=horizon,
            paths=paths,
            method=method,
            seed=seed,
            window=window,
            observations=len(returns),
            synthetic_data=synthetic,
            expected_return=result.expected_return,
            probability_of_loss=result.probability_of_loss,
            expected_shortfall_5pct=result.expected_shortfall(0.05),
            terminal_value_base={
                f"p{level}": result.terminal_percentile(level) * total
                for level in simulation.BAND_LEVELS
            },
            max_drawdown_median=result.drawdown_percentile(50),
            max_drawdown_p95=result.drawdown_percentile(95),
            bands=[
                BandPointOut(
                    day=int(day),
                    p5=float(result.bands[5][i] * total),
                    p25=float(result.bands[25][i] * total),
                    p50=float(result.bands[50][i] * total),
                    p75=float(result.bands[75][i] * total),
                    p95=float(result.bands[95][i] * total),
                )
                for i, day in enumerate(result.checkpoints)
            ],
            notes=notes,
        )

    # ----- backtesting ------------------------------------------------------------------------

    def backtest(
        self,
        portfolio_id: uuid.UUID,
        *,
        strategies: list[str],
        window: int,
        lookback: int,
        rebalance_every: int,
        cost_bps: float,
        max_weight: float,
    ) -> BacktestOut:
        portfolio = self.get_portfolio(portfolio_id)
        basis = self._weights_and_returns(portfolio, window)
        returns, weights = basis.returns, basis.weights
        if len(weights) < 2:
            raise UnprocessableError(
                "Backtesting needs at least two open positions", code="not_enough_assets"
            )
        if len(returns) < lookback + rebalance_every:
            raise UnprocessableError(
                f"{len(returns)} daily returns is too few for a lookback of {lookback} plus a "
                f"{rebalance_every}-day holding period",
                code="insufficient_data",
                details={"available": len(returns), "required": lookback + rebalance_every},
            )
        if max_weight * len(weights) < 1 - 1e-9:
            raise UnprocessableError(
                f"max_weight {max_weight} cannot fully invest {len(weights)} assets",
                code="optimization_failed",
            )
        results = [
            backtest.run_backtest(
                returns,
                name,
                lookback=lookback,
                rebalance_every=rebalance_every,
                cost_bps=cost_bps,
                max_weight=max_weight,
                current_weights=weights,
            )
            for name in strategies
        ]
        notes = basis.notes[1:] + [
            f"Walk-forward: every {rebalance_every} trading days each strategy picks weights from "
            f"the previous {lookback} days only, then holds them (weights drift between "
            "rebalances). Trading costs: "
            f"{cost_bps:g} basis points on the traded amount.",
            "The 'current' strategy applies today's weights throughout, so it benefits from "
            "knowing today's holdings: treat it as a reference line, not a fair contender.",
            "Past results do not predict future ones. Sharpe uses a 0% risk-free rate.",
        ]
        return BacktestOut(
            portfolio_id=portfolio.id,
            currency=portfolio.base_currency,
            window=window,
            lookback=lookback,
            rebalance_every=rebalance_every,
            cost_bps=cost_bps,
            max_weight=max_weight,
            start_date=results[0].dates[0].date(),
            end_date=results[0].dates[-1].date(),
            synthetic_data=basis.synthetic,
            strategies=[
                BacktestStrategyOut(
                    strategy=r.strategy,
                    total_return=r.total_return,
                    annualized_return=r.annualized_return,
                    annualized_volatility=r.annualized_volatility,
                    sharpe_ratio=r.sharpe_ratio,
                    max_drawdown=r.max_drawdown,
                    average_turnover=r.average_turnover,
                    rebalances=r.rebalances,
                    fallbacks=r.fallbacks,
                    final_weights=r.final_weights,
                    curve=[
                        CurvePointOut(date=d.date(), value=v)
                        for d, v in zip(r.dates, r.values, strict=True)
                    ],
                )
                for r in results
            ],
            notes=notes,
        )

    # ----- performance over time ---------------------------------------------------------------

    def performance(self, portfolio_id: uuid.UUID) -> PerformanceOut:
        portfolio = self.get_portfolio(portfolio_id)
        book = self._ledger(portfolio)
        transactions = self._transactions(portfolio.id)
        if not transactions:
            raise UnprocessableError("The portfolio has no transactions", code="empty_portfolio")

        frames: dict[uuid.UUID, pd.DataFrame] = {}
        for asset_id, history in book.histories.items():
            if history.frame.empty:
                raise UnprocessableError("Some positions have no price data", code="no_price_data")
            frames[asset_id] = history.frame
        first_trade = pd.Timestamp(transactions[0].trade_date)
        dates = sorted(set().union(*(f.index[f.index >= first_trade] for f in frames.values())))
        if len(dates) < 2:
            raise UnprocessableError(
                "Not enough price history after the first trade", code="insufficient_data"
            )
        index = pd.DatetimeIndex(dates)

        quantity = {a: pd.Series(0.0, index=index) for a in frames}
        flows = pd.Series(0.0, index=index)
        for t in transactions:
            history = book.histories[t.asset_id]
            slot = int(index.searchsorted(pd.Timestamp(t.trade_date)))
            if slot >= len(index):
                continue  # traded after the last price: no effect on the series yet
            sign = 1.0 if t.side == "BUY" else -1.0
            rate = 1.0
            if history.currency != portfolio.base_currency:
                rate, _ = self._rate_on(book.fx[history.currency], t.trade_date)
            gross = float(t.quantity) * float(t.price)
            fees = float(t.fees)
            quantity[t.asset_id].iloc[slot:] += sign * float(t.quantity)
            flows.iloc[slot] += (gross + fees if sign > 0 else -(gross - fees)) * rate

        value = pd.Series(0.0, index=index)
        for asset_id, frame in frames.items():
            history = book.histories[asset_id]
            price = frame["close"].reindex(index).ffill()
            if history.currency != portfolio.base_currency:
                rates = book.fx[history.currency]
                rates = rates.reindex(rates.index.union(index)).ffill().reindex(index)
                price = price * rates
            held = quantity[asset_id] > 1e-12
            if bool((held & price.isna()).any()):
                raise UnprocessableError(
                    "Some positions have no price (or exchange rate) for part of their history",
                    code="no_price_data",
                )
            value += (quantity[asset_id] * price.fillna(0.0)).where(held, 0.0)

        result = performance.summarize(value, flows)
        values, invested, twr = result.values, result.net_invested, result.twr_index
        step = max(1, -(-len(values) // 400))
        keep = sorted(set(range(0, len(values), step)) | {len(values) - 1})
        synthetic = any(h.synthetic for h in book.histories.values())
        notes = [
            "Time-weighted return: removes the effect of when you added or withdrew money. "
            "Trades are treated as made at that day's price and holdings are valued at closing "
            "prices; fees count as money put in.",
            "Values use closing prices (not adjusted for dividends), in "
            f"{portfolio.base_currency} at each day's exchange rate.",
        ]
        if book.rate_fallback:
            notes.append(
                "Some trades predate the stored exchange rates; the earliest rate was used."
            )
        if synthetic:
            notes.append("Prices come from a synthetic demo source: not real performance.")
        current = float(values.iloc[-1])
        return PerformanceOut(
            portfolio_id=portfolio.id,
            currency=portfolio.base_currency,
            start_date=values.index[0].date(),
            end_date=values.index[-1].date(),
            current_value_base=current,
            net_invested_base=float(invested.iloc[-1]),
            gain_base=current - float(invested.iloc[-1]),
            twr_total=result.total_return,
            twr_annualized=result.annualized_return,
            annualized_volatility=result.annualized_volatility,
            max_drawdown=result.max_drawdown,
            synthetic_data=synthetic,
            curve=[
                PerformancePointOut(
                    date=values.index[i].date(),
                    value_base=float(values.iloc[i]),
                    net_invested_base=float(invested.iloc[i]),
                    twr_index=float(twr.iloc[i]),
                )
                for i in keep
            ],
            notes=notes,
        )
