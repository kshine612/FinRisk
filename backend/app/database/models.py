"""Imports every module's models so Base.metadata is complete.

Alembic and the test fixtures import this file. Feature modules never do; this keeps
the module-independence rule intact.
"""

from app.modules.auth import models as auth_models
from app.modules.jobs import models as jobs_models
from app.modules.market_data import models as market_data_models
from app.modules.portfolio import models as portfolio_models

__all__ = ["auth_models", "jobs_models", "market_data_models", "portfolio_models"]
