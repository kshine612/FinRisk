from fastapi import APIRouter, Depends

from app.modules.advisor.router import router as advisor_router
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.router import router as auth_router
from app.modules.jobs.router import router as jobs_router
from app.modules.market_analysis.router import router as market_analysis_router
from app.modules.market_data.router import router as market_data_router
from app.modules.portfolio.router import router as portfolio_router
from app.modules.risk_analysis.router import router as risk_analysis_router

api_router = APIRouter()

# Authentication itself is public (register, login); /auth/me guards itself.
api_router.include_router(auth_router)

# Authentication is applied here so feature modules never import the auth module.
_protected = [Depends(get_current_user)]
api_router.include_router(market_data_router, dependencies=_protected)
api_router.include_router(market_analysis_router, dependencies=_protected)
api_router.include_router(risk_analysis_router, dependencies=_protected)
api_router.include_router(portfolio_router, dependencies=_protected)
api_router.include_router(jobs_router, dependencies=_protected)
api_router.include_router(advisor_router, dependencies=_protected)

# Add module routers here as they are implemented.
