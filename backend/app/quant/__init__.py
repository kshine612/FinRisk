"""Pure calculation code: indicators, risk metrics, optimizer math, backtest core.

Nothing in this package may import FastAPI, SQLAlchemy, or any app module. Feature modules
and the ml/ workspace both import from here, so training and serving share one
implementation. The import-linter contract in pyproject.toml enforces this.
"""
