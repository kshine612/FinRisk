import uuid
from datetime import date

from pydantic import BaseModel


class MaxDrawdownOut(BaseModel):
    depth: float  # fraction of the peak value lost
    peak_date: date | None  # null when the peak is the start of the window
    trough_date: date | None


class RiskMetricsOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    currency: str  # the currency the returns are measured in
    window: int
    observations: int
    start_date: date
    end_date: date
    synthetic_data: bool
    confidence: float
    risk_free_rate: float  # annual, simple
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: MaxDrawdownOut
    value_at_risk_1d: float  # loss as a fraction of position value
    expected_shortfall_1d: float
    notes: list[str]
