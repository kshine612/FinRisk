import uuid

from pydantic import BaseModel


class BandPointOut(BaseModel):
    day: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class ProjectionOut(BaseModel):
    horizon_days: int
    paths: int
    expected_return: float  # mean outcome over all simulated paths, as a fraction
    probability_of_loss: float
    expected_shortfall_5pct: float  # average loss over the worst 5% of paths
    terminal_value: dict[str, float]  # p5, p25, p50, p75, p95 in the chosen currency
    max_drawdown_median: float
    bands: list[BandPointOut]  # value of the investment over time


class AllocationOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    name: str
    asset_class: str
    weight: float
    amount: float  # in the chosen currency
    price: float  # latest price per unit in the chosen currency
    units: float  # amount / price, fractional
    outlook_score: float
    outlook_label: str


class ProfileOut(BaseModel):
    risk: str
    title: str
    description: str
    objective: str
    converged: bool
    historical_return: float  # annualised, of this mix over the history window
    historical_volatility: float
    historical_sharpe: float | None
    allocations: list[AllocationOut]
    projection: ProjectionOut


class AssetRankOut(BaseModel):
    rank: int
    asset_id: uuid.UUID
    symbol: str
    name: str
    asset_class: str
    rank_score: float
    outlook_score: float
    outlook_label: str
    annual_return: float
    annual_volatility: float
    sharpe: float | None


class RecommendationOut(BaseModel):
    amount: float
    currency: str
    horizon_years: int
    risk: str  # the profile the user asked for
    window: int
    observations: int
    synthetic_data: bool
    recommended: ProfileOut
    profiles: list[ProfileOut]  # conservative, balanced, growth for comparison
    ranking: list[AssetRankOut]  # best single assets first
    notes: list[str]
