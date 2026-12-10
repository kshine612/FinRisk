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
