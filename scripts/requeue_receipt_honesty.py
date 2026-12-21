#!/usr/bin/env python3
"""Re-queue dishonest receipt rows on a disposable cohort.

Targets ``receipt_status IN ('ok','partial')`` with null ``onchain_direction``:
resets receipt fields to ``not_attempted`` and enqueues ``retry`` work items so a
running featuring enrichment loop re-decodes each leg.

Requires ``--i-am-using-disposable-db``. Not part of verify.py / CI.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.storage.database import create_async_db_engine
from polymarket_insider_tracker.storage.models import TradeModel
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

_SELECT = text("""
    SELECT observation_id, trade_ts
    FROM trades
    WHERE receipt_status IN ('ok', 'partial')
      AND onchain_direction IS NULL
    ORDER BY trade_ts
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db")
    url = args.database_url or os.environ.get("DATABASE_URL", "")
    if not url:
        return _fail("DATABASE_URL / --database-url required")
    return asyncio.run(_run(url, limit=args.limit, dry_run=args.dry_run))


async def _run(database_url: str, *, limit: int, dry_run: bool) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            rows = [
                dict(row) for row in (await session.execute(_SELECT, {"limit_n": limit})).mappings()
            ]
            if dry_run:
                print(f"dry_run would reset+requeue {len(rows)} rows")
                return 0
            reset = await _reset_rows(session, rows)
            queued = await _enqueue(session, rows)
            await session.commit()
        print(f"reset={reset} enqueued_retry={queued}")
        return 0
    finally:
        await engine.dispose()


async def _reset_rows(session: AsyncSession, rows: Sequence[Mapping[str, object]]) -> int:
    count = 0
    for observation_id, trade_ts in (_row_ids(row) for row in rows):
        trade = await session.get(
            TradeModel,
            {"trade_ts": trade_ts, "observation_id": observation_id},
        )
        if trade is None:
            continue
        trade.receipt_status = "not_attempted"
        trade.onchain_direction = None
        trade.block_number = None
        trade.log_index = None
        trade.fee_usdc = None
        count += 1
    await session.flush()
    return count


async def _enqueue(session: AsyncSession, rows: Sequence[Mapping[str, object]]) -> int:
    archive = ArchiveSettings()
    repo = FeaturingEnrichmentRepository(session)
    now = datetime.now(UTC)
    queued = 0
    for observation_id, trade_ts in (_row_ids(row) for row in rows):
        created = await repo.enqueue_rematerialize(
            observation_id=observation_id,
            trade_ts=trade_ts,
            enrichment_budget_version=archive.enrichment_budget_version,
            enqueued_at=now,
        )
        if created is not None:
            queued += 1
    return queued


def _row_ids(row: Mapping[str, object]) -> tuple[str, datetime]:
    observation_id = row["observation_id"]
    trade_ts = row["trade_ts"]
    if not isinstance(trade_ts, datetime):
        raise TypeError("trade_ts must be a datetime")
    return str(observation_id), trade_ts


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
