"""Command line helpers.

uv run python -m app.cli seed
uv run python -m app.cli ingest [--start 2023-01-01] [--end 2026-12-01] [--symbol RELIANCE]
"""

import argparse
import sys
from datetime import UTC, date, datetime, timedelta

from app.database.seed import seed_reference_data
from app.database.session import get_session_factory
from app.modules.market_data.providers.registry import build_providers
from app.modules.market_data.repositories.assets import AssetRepository
from app.modules.market_data.services.ingestion import IngestionResult, IngestionService


def _print_result(result: IngestionResult) -> None:
    print(
        f"{result.symbol:<10} source={result.source:<6} fetched={result.fetched:<5} "
        f"written={result.written:<5} rejected={len(result.rejected)}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="Create the demo data source and seed assets (idempotent)")
    ingest = sub.add_parser("ingest", help="Fetch and store daily bars (idempotent)")
    ingest.add_argument("--start", type=date.fromisoformat)
    ingest.add_argument("--end", type=date.fromisoformat)
    ingest.add_argument("--symbol", help="Limit to one symbol")
    args = parser.parse_args(argv)

    with get_session_factory()() as db:
        if args.command == "seed":
            seed_reference_data(db)
            print("Seeded reference data.")
            return 0

        today = datetime.now(UTC).date()
        end = args.end or today
        start = args.start or end - timedelta(days=3 * 365)
        service = IngestionService(db, build_providers())
        if args.symbol:
            assets = [a for a in AssetRepository(db).list_assets() if a.symbol == args.symbol]
            if not assets:
                print(f"No active asset with symbol {args.symbol}", file=sys.stderr)
                return 1
            for asset in assets:
                _print_result(service.ingest_asset(asset, start, end))
            return 0
        results, failures = service.ingest_all(start, end)
        for result in results:
            _print_result(result)
        for symbol, reason in failures.items():
            print(f"FAILED {symbol}: {reason}", file=sys.stderr)
        return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
