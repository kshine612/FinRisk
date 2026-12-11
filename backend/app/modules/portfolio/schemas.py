import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PortfolioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    base_currency: str = Field(default="INR", pattern="^[A-Z]{3}$")


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    base_currency: str
    created_at: datetime


class TransactionCreate(BaseModel):
    asset_id: uuid.UUID
    side: Literal["BUY", "SELL"]
    trade_date: date
    quantity: Decimal = Field(gt=0, max_digits=24, decimal_places=8)
    price: Decimal = Field(gt=0, max_digits=18, decimal_places=6, description="Asset currency")
    fees: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=6)


class TransactionOut(BaseModel):
    """Decimals serialize as JSON strings, so money never passes through floats."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID
    side: str
    trade_date: date
    quantity: Decimal
    price: Decimal
    fees: Decimal


class PositionOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    currency: str  # the asset's own currency; cost and P&L are in it
    quantity: Decimal
    average_cost: Decimal
    cost_basis: Decimal
    realized_pnl: Decimal
    last_price: float | None
    last_price_date: date | None
    market_value: float | None  # asset currency
    unrealized_pnl: float | None  # asset currency
    market_value_base: float | None
    # Base-currency P&L uses the exchange rate on each trade date, so it includes currency moves.
    cost_basis_base: float
    unrealized_pnl_base: float | None
    realized_pnl_base: float
    weight: float | None  # share of total market value in the base currency
    synthetic_data: bool


class PortfolioSummary(BaseModel):
    portfolio_id: uuid.UUID
    base_currency: str
    total_market_value_base: float
    total_cost_basis_base: float
    total_unrealized_pnl_base: float
    total_realized_pnl_base: float  # includes positions that have since been closed
    positions: list[PositionOut]
    notes: list[str]


class MaxDrawdownOut(BaseModel):
    depth: float
    peak_date: date | None
    trough_date: date | None


class RiskContributionOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    weight: float
    risk_share: float  # share of portfolio variance


class PortfolioRiskOut(BaseModel):
    portfolio_id: uuid.UUID
    currency: str
    window: int
    observations: int
    start_date: date
    end_date: date
    synthetic_data: bool
    confidence: float
    risk_free_rate: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: MaxDrawdownOut
    value_at_risk_1d: float
    expected_shortfall_1d: float
    contributions: list[RiskContributionOut]
    correlations: dict[str, dict[str, float | None]]
    notes: list[str]


class AllocationOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    current_weight: float
    target_weight: float


class PortfolioStats(BaseModel):
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None


class OptimizationOut(BaseModel):
    portfolio_id: uuid.UUID
    objective: str
    currency: str
    window: int
    observations: int
    max_weight: float
    risk_free_rate: float
    converged: bool
    synthetic_data: bool
    allocations: list[AllocationOut]
    current: PortfolioStats
    target: PortfolioStats
    notes: list[str]


class ShockIn(BaseModel):
    """A hypothetical shock. Values are fractional changes: -0.2 is a 20% fall."""

    name: str = Field(min_length=1, max_length=60)
    equity: float = Field(default=0.0, ge=-0.99, le=5.0, description="Equity price change")
    gold: float = Field(default=0.0, ge=-0.99, le=5.0, description="Gold price change")
    fx: float = Field(
        default=0.0, ge=-0.9, le=5.0, description="Foreign currencies against the base currency"
    )


class StressRequest(BaseModel):
    scenarios: list[ShockIn] = Field(default_factory=list, max_length=10)
    include_standard: bool = True
    window: int = Field(default=504, ge=250, le=2520)


class PositionImpactOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    change_base: float
    change_pct: float


class ScenarioOut(BaseModel):
    name: str
    description: str
    custom: bool
    equity: float
    gold: float
    fx: float
    change_base: float
    change_pct: float
    value_after_base: float
    positions: list[PositionImpactOut]


class HistoricalWindowOut(BaseModel):
    horizon_days: int
    worst_return: float
    change_base: float  # that return applied to today's value
    start_date: date
    end_date: date


class StressOut(BaseModel):
    portfolio_id: uuid.UUID
    currency: str
    total_value_base: float
    window: int
    observations: int
    synthetic_data: bool
    scenarios: list[ScenarioOut]
    historical: list[HistoricalWindowOut]
    notes: list[str]


class BandPointOut(BaseModel):
    day: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class SimulationOut(BaseModel):
    portfolio_id: uuid.UUID
    currency: str
    start_value_base: float
    horizon: int
    paths: int
    method: str
    seed: int
    window: int
    observations: int
    synthetic_data: bool
    expected_return: float
    probability_of_loss: float
    expected_shortfall_5pct: float  # average loss over the worst 5% of paths
    terminal_value_base: dict[str, float]  # percentile label -> value
    max_drawdown_median: float
    max_drawdown_p95: float
    bands: list[BandPointOut]  # portfolio value in the base currency over time
    notes: list[str]


class CurvePointOut(BaseModel):
    date: date
    value: float  # growth of 1.0 invested at the start


class BacktestStrategyOut(BaseModel):
    strategy: str
    total_return: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    max_drawdown: float
    average_turnover: float
    rebalances: int
    fallbacks: int
    final_weights: dict[str, float]
    curve: list[CurvePointOut]


class BacktestOut(BaseModel):
    portfolio_id: uuid.UUID
    currency: str
    window: int
    lookback: int
    rebalance_every: int
    cost_bps: float
    max_weight: float
    start_date: date
    end_date: date
    synthetic_data: bool
    strategies: list[BacktestStrategyOut]
    notes: list[str]


class PerformancePointOut(BaseModel):
    date: date
    value_base: float
    net_invested_base: float
    twr_index: float  # growth of 1.0, time-weighted


class PerformanceOut(BaseModel):
    portfolio_id: uuid.UUID
    currency: str
    start_date: date
    end_date: date
    current_value_base: float
    net_invested_base: float
    gain_base: float  # current value minus net invested (fees count against it)
    twr_total: float
    twr_annualized: float | None  # null for histories shorter than 60 days
    annualized_volatility: float | None
    max_drawdown: float
    synthetic_data: bool
    curve: list[PerformancePointOut]
    notes: list[str]
