#!/usr/bin/env python3
"""Scratch-only: rematerialize Core trade_features under the current feature_version.

Use after Core producer semantics change. Inserts ``live_as_of`` (and
``fully_enriched`` when fingerprint is strong) for eligible legs that lack rows at
``ArchiveSettings.feature_version``. Never overwrites prior feature_versions.

Requires ``--i-am-using-disposable-db``. Never burn-in.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polymarket_insider_tracker.archive_feature_pin import (
    mismatch_message,
    report_feature_version,
)
from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.core_snapshot_build import (
    build_core_producer_result,
)
from polymarket_insider_tracker.ingestor.archive.fingerprint import compute_fill_fingerprint
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    FULLY_ENRICHED,
    LIVE_AS_OF,
)
from polymarket_insider_tracker.ingestor.archive.trade_features import merge_core_payload
from polymarket_insider_tracker.storage.database import create_async_db_engine
from polymarket_insider_tracker.storage.models import TradeModel
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

_SELECT = text("""
    SELECT observation_id, trade_ts
    FROM trades t
    WHERE t.featuring_reason = 'eligible'
      AND t.receipt_status IN ('ok', 'partial')
      AND NOT EXISTS (
        SELECT 1
        FROM trade_features tf
        WHERE tf.observation_id = t.observation_id
          AND tf.trade_ts = t.trade_ts
          AND tf.feature_version = :feature_version
      )
    ORDER BY t.trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    prepared = _prepared_rematerialize(args)
    if isinstance(prepared, int):
        return prepared
    url, archive = prepared
    if args.dry_run:
        return asyncio.run(_dry(url, limit=args.limit, feature_version=archive.feature_version))
    return asyncio.run(_run(url, limit=args.limit, archive=archive))


def _prepared_rematerialize(args: argparse.Namespace) -> tuple[str, ArchiveSettings] | int:
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    url = args.database_url or os.environ.get("DATABASE_URL", "")
    if not url:
        return _fail("DATABASE_URL / --database-url required")
    archive = ArchiveSettings()
    report_feature_version(archive.feature_version)
    pinned = mismatch_message(archive.feature_version, expect=args.expect_feature_version)
    if pinned is not None:
        return _fail(pinned)
    return url, archive


async def _dry(database_url: str, *, limit: int, feature_version: str) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            rows = list(
                (
                    await session.execute(
                        _SELECT, {"limit_n": limit, "feature_version": feature_version}
                    )
                ).mappings()
            )
        print(f"dry_run would rematerialize {len(rows)} rows feature_version={feature_version}")
        return 0
    finally:
        await engine.dispose()


async def _run(database_url: str, *, limit: int, archive: ArchiveSettings) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    live_n = fully_n = 0
    try:
        async with factory() as session:
            rows = list(
                (
                    await session.execute(
                        _SELECT,
                        {"limit_n": limit, "feature_version": archive.feature_version},
                    )
                ).mappings()
            )
            for row in rows:
                live, fully = await _insert_one(session, dict(row), archive=archive)
                live_n += int(live)
                fully_n += int(fully)
            await session.commit()
        print(
            f"rematerialized live_as_of={live_n} fully_enriched={fully_n} "
            f"candidates={len(rows)} feature_version={archive.feature_version}"
        )
        return 0
    finally:
        await engine.dispose()


async def _insert_one(
    session: AsyncSession, row: Mapping[str, Any], *, archive: ArchiveSettings
) -> tuple[bool, bool]:
    trade = await session.get(
        TradeModel,
        {"trade_ts": row["trade_ts"], "observation_id": str(row["observation_id"])},
    )
    if trade is None:
        return False, False
    fp = compute_fill_fingerprint(
        transaction_hash=str(trade.transaction_hash or ""),
        token_id=str(trade.token_id or ""),
        fingerprint_version=archive.fingerprint_version,
        log_index=trade.log_index,
        price=trade.price,
        size_shares=trade.size_shares,
    )
    live_payload = await _core_payload(session, trade, fp.strength, LIVE_AS_OF)
    repo = FeaturingEnrichmentRepository(session)
    now = datetime.now(UTC)
    live = await repo.insert_live_as_of_features(
        observation_id=trade.observation_id,
        trade_ts=trade.trade_ts,
        feature_version=archive.feature_version,
        enrichment_budget_version=archive.enrichment_budget_version,
        fingerprint_version=fp.fingerprint_version,
        payload=live_payload,
        materialized_at=now,
    )
    fully = None
    if fp.strength == "strong":
        fully_payload = await _core_payload(session, trade, fp.strength, FULLY_ENRICHED)
        fully = await repo.insert_fully_enriched_features(
            observation_id=trade.observation_id,
            trade_ts=trade.trade_ts,
            feature_version=archive.feature_version,
            enrichment_budget_version=archive.enrichment_budget_version,
            fingerprint_version=fp.fingerprint_version,
            payload=fully_payload,
            materialized_at=now,
        )
    return live is not None, fully is not None


async def _core_payload(
    session: AsyncSession, trade: TradeModel, strength: str, contract: str
) -> dict[str, object]:
    core = await build_core_producer_result(session, trade, order_as_of_contract=contract)
    return merge_core_payload(
        {"strength": strength},
        core_values=core.values,
        core_status=core.status,
        field_status=core.field_status,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--expect-feature-version",
        default="",
        help="Refuse unless ArchiveSettings.feature_version equals this pin",
    )
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    if "--database-url" not in sys.argv and os.environ.get("DATABASE_URL"):
        sys.argv.extend(["--database-url", os.environ["DATABASE_URL"]])
    raise SystemExit(main())
