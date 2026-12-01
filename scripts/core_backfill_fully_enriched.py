#!/usr/bin/env python3
"""Scratch-only: insert ``fully_enriched`` Core snapshots for pre-Core ``live_as_of`` rows.

``live_as_of`` is immutable. Rows written before §2 Core landed only have
``{"strength": ...}``. For strong fingerprints, a later materialize pass inserts
``fully_enriched`` with Core (same path as enrichment rematerialize).

Requires ``--i-am-using-disposable-db``. Never burn-in.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polymarket_insider_tracker.ingestor.archive.single_trade_core import (
    SingleTradeCoreInputs,
    match_once_notionals,
    produce_single_trade_core,
)
from polymarket_insider_tracker.ingestor.archive.trade_features import merge_core_payload
from polymarket_insider_tracker.storage.database import create_async_db_engine
from polymarket_insider_tracker.storage.models import TradeModel
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

_SELECT = text("""
    SELECT
      tf.observation_id,
      tf.trade_ts,
      tf.feature_version,
      tf.enrichment_budget_version,
      tf.fingerprint_version,
      tf.payload ->> 'strength' AS strength,
      t.side,
      t.price,
      t.size_shares,
      t.notional_usdc,
      t.condition_id
    FROM trade_features tf
    JOIN trades t
      ON t.observation_id = tf.observation_id
     AND t.trade_ts = tf.trade_ts
    WHERE tf.order_as_of_contract = 'live_as_of'
      AND tf.payload -> 'core' IS NULL
      AND tf.payload ->> 'strength' = 'strong'
      AND NOT EXISTS (
        SELECT 1
        FROM trade_features fe
        WHERE fe.observation_id = tf.observation_id
          AND fe.feature_version = tf.feature_version
          AND fe.order_as_of_contract = 'fully_enriched'
      )
    ORDER BY tf.trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    url = args.database_url or os.environ.get("DATABASE_URL", "")
    if not url:
        return _fail("DATABASE_URL / --database-url required")
    if args.dry_run:
        return asyncio.run(_dry(url, limit=args.limit))
    return asyncio.run(_run(url, limit=args.limit))


async def _dry(database_url: str, *, limit: int) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            rows = list((await session.execute(_SELECT, {"limit_n": limit})).mappings())
        print(f"dry_run would insert fully_enriched for {len(rows)} strong live_as_of rows")
        return 0
    finally:
        await engine.dispose()


async def _run(database_url: str, *, limit: int) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    inserted = 0
    try:
        async with factory() as session:
            rows = list((await session.execute(_SELECT, {"limit_n": limit})).mappings())
            for row in rows:
                if await _insert_one(session, row):
                    inserted += 1
            await session.commit()
        print(f"inserted_fully_enriched={inserted} candidates={len(rows)}")
        return 0
    finally:
        await engine.dispose()


async def _insert_one(session: AsyncSession, row: Mapping[str, Any]) -> bool:
    notionals = await _window_notionals(
        session,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
    )
    volume = sum(notionals, start=Decimal(0)) if notionals else None
    side = str(row["side"] or "")
    core = produce_single_trade_core(
        SingleTradeCoreInputs(
            price=Decimal(str(row["price"])),
            size_shares=Decimal(str(row["size_shares"])),
            notional_usdc=Decimal(str(row["notional_usdc"])),
            exposure_increases=side.upper() == "BUY",
            trade_ts=row["trade_ts"],
            end_date=None,
            market_notionals_fp_once=notionals,
            market_volume_fp_once=volume,
        )
    )
    payload = merge_core_payload(
        {"strength": row["strength"]},
        core_values=core.values,
        core_status=core.status,
    )
    created = await FeaturingEnrichmentRepository(session).insert_fully_enriched_features(
        observation_id=str(row["observation_id"]),
        trade_ts=row["trade_ts"],
        feature_version=str(row["feature_version"]),
        enrichment_budget_version=str(row["enrichment_budget_version"]),
        fingerprint_version=str(row["fingerprint_version"]),
        payload=payload,
        materialized_at=datetime.now(UTC),
    )
    return created is not None


async def _window_notionals(
    session: AsyncSession, *, condition_id: str, trade_ts: datetime
) -> list[Decimal]:
    window_start = trade_ts - timedelta(hours=24)
    result = await session.execute(
        select(TradeModel.fill_fingerprint, TradeModel.notional_usdc)
        .where(TradeModel.condition_id == condition_id)
        .where(TradeModel.trade_ts >= window_start)
        .where(TradeModel.trade_ts < trade_ts)
        .where(TradeModel.fill_fingerprint.is_not(None))
    )
    pairs = [(str(fp), Decimal(n)) for fp, n in result.all() if fp is not None and n is not None]
    return match_once_notionals(pairs)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    if "--database-url" not in sys.argv and os.environ.get("DATABASE_URL"):
        sys.argv.extend(["--database-url", os.environ["DATABASE_URL"]])
    raise SystemExit(main())
