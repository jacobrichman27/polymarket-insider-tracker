#!/usr/bin/env python3
"""Bulk-sync Dune users_address_lookup_v2 into proxy_funding.

Never calls Dune per fill. Requires ``--i-am-using-disposable-db``. Refuses the
live ``polymarket_tracker`` warehouse. Does not rematerialize ``trade_features``.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from pydantic import ValidationError

from polymarket_insider_tracker.config import Settings, get_settings
from polymarket_insider_tracker.ingestor.archive.dune_identity_sync import (
    DuneIdentitySyncResult,
    sync_dune_identity,
)
from polymarket_insider_tracker.ingestor.archive.dune_sql_client import DuneSqlClient, DuneSqlError
from polymarket_insider_tracker.storage.database import (
    create_async_db_engine,
    create_async_session_factory,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url


def main() -> int:
    args = _parser().parse_args()
    prepared = _prepare_sync(args)
    if isinstance(prepared, int):
        return prepared
    database_url, api_key = prepared
    try:
        result = asyncio.run(_run(database_url, api_key, args.batch_size))
    except DuneSqlError as exc:
        return _fail(str(exc))
    _print_result(result)
    return 0


def _prepare_sync(args: argparse.Namespace) -> tuple[str, str] | int:
    if not args.i_am_using_disposable_db:
        return _fail("refusing to write without --i-am-using-disposable-db")
    database_url = args.database_url or os.environ.get("DATABASE_URL") or ""
    refused = _refuse_live(database_url)
    if refused is not None:
        return refused
    api_key = os.environ.get("ARCHIVE_DUNE_API_KEY", "").strip()
    filled = _fill_from_settings(database_url, api_key)
    if isinstance(filled, int):
        return filled
    return filled


def _fill_from_settings(database_url: str, api_key: str) -> tuple[str, str] | int:
    database_url, api_key, refused = _maybe_load_settings(database_url, api_key)
    if refused is not None:
        return refused
    missing = _missing_sync_input(database_url, api_key)
    if missing is not None:
        return missing
    return database_url, api_key


def _maybe_load_settings(database_url: str, api_key: str) -> tuple[str, str, int | None]:
    if database_url and api_key:
        return database_url, api_key, None
    loaded = _settings_or_none()
    database_url, api_key = _apply_settings(loaded, database_url, api_key)
    return database_url, api_key, _refuse_live(database_url)


def _missing_sync_input(database_url: str, api_key: str) -> int | None:
    if not api_key:
        return _fail("ARCHIVE_DUNE_API_KEY is required for Dune identity sync")
    if not database_url:
        return _fail("DATABASE_URL is required for Dune identity sync")
    return None


def _apply_settings(loaded: Settings | None, database_url: str, api_key: str) -> tuple[str, str]:
    if loaded is None:
        return database_url, api_key
    url = database_url or loaded.database.url
    key = api_key
    if not key and loaded.archive.dune_api_key is not None:
        key = loaded.archive.dune_api_key.get_secret_value().strip()
    return url, key


def _refuse_live(database_url: str) -> int | None:
    if database_url and _is_live_warehouse(database_url):
        return _fail("refusing live warehouse polymarket_tracker")
    return None


def _print_result(result: DuneIdentitySyncResult) -> None:
    print(
        "dune identity sync "
        f"run_id={result.run_id} wallets={result.wallets_requested} "
        f"rows_read={result.rows_read} rows_written={result.rows_written} "
        f"credits={result.credits_used or 'unknown'} watermark={result.watermark or 'none'}"
    )


async def _run(database_url: str, api_key: str, batch_size: int) -> DuneIdentitySyncResult:
    engine = create_async_db_engine(database_url)
    factory = create_async_session_factory(engine)
    client = DuneSqlClient(api_key=api_key)
    try:
        async with factory() as session:
            result = await sync_dune_identity(session, client, batch_size=batch_size)
            await session.commit()
            return result
    finally:
        await engine.dispose()


def _settings_or_none() -> Settings | None:
    try:
        return get_settings()
    except ValidationError:
        return None


def _is_live_warehouse(database_url: str) -> bool:
    normalized = normalize_database_url(database_url)
    return normalized.rstrip("/").endswith("/polymarket_tracker")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
