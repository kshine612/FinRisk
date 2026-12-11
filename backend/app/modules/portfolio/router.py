import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.exceptions import UnprocessableError
from app.core.ports import (
    PriceHistorySource,
    get_current_user_id,
    get_price_history_source,
)
from app.database.session import get_db
from app.modules.portfolio.schemas import (
    BacktestOut,
    OptimizationOut,
    PerformanceOut,
    PortfolioCreate,
    PortfolioOut,
    PortfolioRiskOut,
    PortfolioSummary,
    SimulationOut,
    StressOut,
    StressRequest,
    TransactionCreate,
    TransactionOut,
)
from app.modules.portfolio.service import PortfolioService
from app.quant.backtest import STRATEGIES
from app.quant.portfolio import Objective
from app.quant.simulation import Method

router = APIRouter(prefix="/portfolios", tags=["portfolios"])


def get_service(
    db: Annotated[Session, Depends(get_db)],
    history: Annotated[PriceHistorySource, Depends(get_price_history_source)],
    user_id: Annotated[uuid.UUID, Depends(get_current_user_id)],
) -> PortfolioService:
    return PortfolioService(db, history, user_id)


Service = Annotated[PortfolioService, Depends(get_service)]
Window = Annotated[int, Query(ge=250, le=2520, description="Most recent N daily returns")]
RiskFree = Annotated[float, Query(ge=0.0, le=1.0, description="Annual simple rate")]


@router.post("", response_model=PortfolioOut, status_code=status.HTTP_201_CREATED)
def create_portfolio(data: PortfolioCreate, service: Service) -> PortfolioOut:
    return PortfolioOut.model_validate(service.create_portfolio(data))


@router.get("", response_model=list[PortfolioOut])
def list_portfolios(service: Service) -> list[PortfolioOut]:
    return [PortfolioOut.model_validate(p) for p in service.list_portfolios()]


@router.get("/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(portfolio_id: uuid.UUID, service: Service) -> PortfolioOut:
    return PortfolioOut.model_validate(service.get_portfolio(portfolio_id))


@router.delete("/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_portfolio(portfolio_id: uuid.UUID, service: Service) -> Response:
    service.delete_portfolio(portfolio_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{portfolio_id}/transactions",
    response_model=TransactionOut,
    status_code=status.HTTP_201_CREATED,
)
def add_transaction(
    portfolio_id: uuid.UUID, data: TransactionCreate, service: Service
) -> TransactionOut:
    return TransactionOut.model_validate(service.add_transaction(portfolio_id, data))


@router.get("/{portfolio_id}/transactions", response_model=list[TransactionOut])
def list_transactions(portfolio_id: uuid.UUID, service: Service) -> list[TransactionOut]:
    return [TransactionOut.model_validate(t) for t in service.list_transactions(portfolio_id)]


@router.get("/{portfolio_id}/positions", response_model=PortfolioSummary)
def get_positions(portfolio_id: uuid.UUID, service: Service) -> PortfolioSummary:
    return service.summary(portfolio_id)


@router.get("/{portfolio_id}/risk", response_model=PortfolioRiskOut)
def get_portfolio_risk(
    portfolio_id: uuid.UUID,
    service: Service,
    window: Window = 252,
    confidence: Annotated[float, Query(gt=0.5, lt=1.0)] = 0.95,
    risk_free_rate: RiskFree = 0.0,
) -> PortfolioRiskOut:
    return service.risk(
        portfolio_id, window=window, confidence=confidence, risk_free_rate=risk_free_rate
    )


@router.get("/{portfolio_id}/optimization", response_model=OptimizationOut)
def get_optimization(
    portfolio_id: uuid.UUID,
    service: Service,
    objective: Objective = "min_variance",
    window: Window = 252,
    max_weight: Annotated[float, Query(gt=0.0, le=1.0)] = 1.0,
    risk_free_rate: RiskFree = 0.0,
) -> OptimizationOut:
    return service.optimize(
        portfolio_id,
        objective=objective,
        window=window,
        max_weight=max_weight,
        risk_free_rate=risk_free_rate,
    )


@router.post("/{portfolio_id}/stress", response_model=StressOut)
def run_stress_test(
    portfolio_id: uuid.UUID, service: Service, request: StressRequest | None = None
) -> StressOut:
    """Standard and custom what-if scenarios, plus the worst historical windows. Read-only."""
    return service.stress(portfolio_id, request or StressRequest())


@router.get("/{portfolio_id}/simulation", response_model=SimulationOut)
def run_simulation(
    portfolio_id: uuid.UUID,
    service: Service,
    horizon: Annotated[int, Query(ge=5, le=756, description="Trading days ahead")] = 252,
    paths: Annotated[int, Query(ge=100, le=5000)] = 2000,
    method: Method = "bootstrap",
    seed: Annotated[int, Query(ge=0, le=2**31 - 1)] = 42,
    window: Window = 504,
) -> SimulationOut:
    return service.simulate(
        portfolio_id, horizon=horizon, paths=paths, method=method, seed=seed, window=window
    )


@router.get("/{portfolio_id}/backtest", response_model=BacktestOut)
def run_backtest(
    portfolio_id: uuid.UUID,
    service: Service,
    strategies: Annotated[
        str, Query(description=f"Comma-separated. Supported: {', '.join(STRATEGIES)}")
    ] = ",".join(STRATEGIES),
    window: Annotated[int, Query(ge=300, le=2520, description="Most recent N daily returns")] = 756,
    lookback: Annotated[int, Query(ge=60, le=504, description="Days used to pick weights")] = 252,
    rebalance_every: Annotated[int, Query(ge=5, le=126, description="Trading days")] = 21,
    cost_bps: Annotated[float, Query(ge=0.0, le=500.0)] = 0.0,
    max_weight: Annotated[float, Query(gt=0.0, le=1.0)] = 1.0,
) -> BacktestOut:
    names: list[str] = []
    for part in strategies.split(","):
        name = part.strip().lower()
        if name and name not in names:
            if name not in STRATEGIES:
                raise UnprocessableError(
                    f"Unknown strategy {name!r}. Supported: {', '.join(STRATEGIES)}",
                    code="unknown_strategy",
                )
            names.append(name)
    if not names:
        raise UnprocessableError("Name at least one strategy", code="unknown_strategy")
    return service.backtest(
        portfolio_id,
        strategies=names,
        window=window,
        lookback=lookback,
        rebalance_every=rebalance_every,
        cost_bps=cost_bps,
        max_weight=max_weight,
    )


@router.get("/{portfolio_id}/performance", response_model=PerformanceOut)
def get_performance(portfolio_id: uuid.UUID, service: Service) -> PerformanceOut:
    """Value, money invested and time-weighted return over the portfolio's life."""
    return service.performance(portfolio_id)
