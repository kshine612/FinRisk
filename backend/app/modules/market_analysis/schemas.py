import uuid
from datetime import date

from pydantic import BaseModel


class IndicatorRow(BaseModel):
    as_of: date
    values: dict[str, float | None]  # null while the indicator is still warming up


class IndicatorsOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    currency: str
    interval: str = "1d"
    price_basis: str = "adjusted"
    synthetic_data: bool
    indicators: list[str]
    rows: list[IndicatorRow]


class ReturnRow(BaseModel):
    as_of: date  # the trading day, or the last trading day of the week or month
    log_return: float
    simple_return: float


class ReturnsOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    currency: str
    period: str
    price_basis: str = "adjusted_close"
    synthetic_data: bool
    rows: list[ReturnRow]


class OutlookFactorOut(BaseModel):
    name: str
    weight: float
    score: float
    value: float
    explanation: str


class OutlookOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    as_of: date
    score: float
    label: str
    factors: list[OutlookFactorOut]
    synthetic_data: bool
    notes: list[str]


class PatternHitOut(BaseModel):
    date: date
    pattern: str
    label: str
    kind: str
    direction: str
    description: str
    close: float


class PatternsOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    as_of: date
    days: int
    counts: dict[str, int]
    patterns: list[PatternHitOut]
    synthetic_data: bool
    notes: list[str]


class ConePointOut(BaseModel):
    day: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class CalibrationOut(BaseModel):
    forecasts: int
    coverage_90: float
    coverage_50: float
    median_abs_error: float


class ForecastOut(BaseModel):
    asset_id: uuid.UUID
    symbol: str
    currency: str
    as_of: date
    last_price: float
    horizon: int
    drift: str
    daily_volatility: float
    annualized_volatility: float
    historical_annualized_volatility: float
    cone: list[ConePointOut]
    calibration: CalibrationOut | None
    synthetic_data: bool
    notes: list[str]
