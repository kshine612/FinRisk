"""Command line helpers.

    uv run python -m app.cli seed
    uv run python -m app.cli ingest [--start 2023-01-01] [--end 2026-12-01] [--symbol RELIANCE]
    uv run python -m app.cli make-admin you@example.com
    uv run python -m app.cli ingest-fx [--base USD] [--quote INR] [--start ...] [--end ...]

`ingest` without --symbol also loads the USDINR rate, which risk analysis needs to express
USD assets in INR.
"""

import argparse
import sys
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.seed import seed_reference_data
from app.database.session import get_session_factory
from app.jobs.ingest import run_ingestion
from app.modules.auth import service as auth_service
from app.modules.market_data.interfaces import ProviderError
from app.modules.market_data.providers.registry import build_fx_providers, build_providers
from app.modules.market_data.repositories.assets import AssetRepository
from app.modules.market_data.services.fx_ingestion import FxIngestionResult, FxIngestionService
from app.modules.market_data.services.ingestion import IngestionResult, IngestionService


def _print_result(result: IngestionResult) -> None:
    print(
        f"{result.symbol:<10} source={result.source:<6} fetched={result.fetched:<5} "
        f"written={result.written:<5} rejected={len(result.rejected)}"
    )


def _print_fx_result(result: FxIngestionResult) -> None:
    print(
        f"{result.pair:<10} source={result.source:<6} fetched={result.fetched:<5} "
        f"written={result.written:<5} rejected={len(result.rejected)}"
    )


def _ingest_fx(db: Session, base: str, quote: str, start: date, end: date) -> int:
    service = FxIngestionService(db, build_fx_providers())
    try:
        _print_fx_result(
            service.ingest_pair(get_settings().MARKET_DATA_PROVIDER, base, quote, start, end)
        )
    except (ProviderError, AppError) as exc:
        print(f"FAILED {base}{quote}: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="Create the demo data source and seed assets (idempotent)")
    ingest = sub.add_parser("ingest", help="Fetch and store daily bars (idempotent)")
    ingest.add_argument("--start", type=date.fromisoformat)
    ingest.add_argument("--end", type=date.fromisoformat)
    ingest.add_argument("--symbol", help="Limit to one symbol")
    fx = sub.add_parser("ingest-fx", help="Fetch and store daily exchange rates (idempotent)")
    fx.add_argument("--base", default="USD")
    fx.add_argument("--quote", default="INR")
    fx.add_argument("--start", type=date.fromisoformat)
    fx.add_argument("--end", type=date.fromisoformat)
    for name, text in (
        ("make-admin", "Let a user see administrator pages (such as background jobs)"),
        ("revoke-admin", "Remove a user's administrator rights"),
    ):
        sub.add_parser(name, help=text).add_argument("email")
    args = parser.parse_args(argv)

    with get_session_factory()() as db:
        if args.command == "seed":
            seed_reference_data(db)
            print("Seeded reference data.")
            return 0

        if args.command in ("make-admin", "revoke-admin"):
            granted = args.command == "make-admin"
            user = auth_service.set_admin(db, args.email, granted)
            if user is None:
                print(f"No user with email {args.email}", file=sys.stderr)
                return 1
            print(f"{user.email} is {'now' if granted else 'no longer'} an administrator.")
            return 0

        end = args.end or datetime.now(UTC).date()
        start = args.start or end - timedelta(days=3 * 365)

        if args.command == "ingest-fx":
            return _ingest_fx(db, args.base.upper(), args.quote.upper(), start, end)

        service = IngestionService(db, build_providers())
        if args.symbol:
            assets = [a for a in AssetRepository(db).list_assets() if a.symbol == args.symbol]
            if not assets:
                print(f"No active asset with symbol {args.symbol}", file=sys.stderr)
                return 1
            for asset in assets:
                _print_result(service.ingest_asset(asset, start, end))
            return 0
        summary = run_ingestion(db, get_settings().MARKET_DATA_PROVIDER, start, end)
        for result in summary.prices:
            _print_result(result)
        for fx_result in summary.fx:
            _print_fx_result(fx_result)
        for name, reason in summary.failures.items():
            print(f"FAILED {name}: {reason}", file=sys.stderr)
        return 0 if summary.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
