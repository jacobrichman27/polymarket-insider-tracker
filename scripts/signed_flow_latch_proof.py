#!/usr/bin/env python3
"""Scratch-only Useful rematerialize census for the signed-flow publish latch.

Rebuilds a bounded ``fully_enriched`` Core+Useful sample at the current
``feature_version``. Requires ``--i-am-using-disposable-db``. Never burn-in.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.core_snapshot_build import (
    build_core_producer_result,
)
from polymarket_insider_tracker.ingestor.archive.fingerprint import compute_fill_fingerprint
from polymarket_insider_tracker.ingestor.archive.trade_features import (
    merge_core_payload,
    merge_useful_payload,
    replace_fully_enriched,
)
from polymarket_insider_tracker.ingestor.archive.useful_snapshot_build import (
    build_useful_producer_result_for_trade,
)
from polymarket_insider_tracker.storage.database import create_async_db_engine
from polymarket_insider_tracker.storage.models import TradeModel

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = (
    REPOSITORY_ROOT
    / "specs"
    / "013-signed-flow-honesty"
    / "evidence"
    / "signed-flow-latch-proof-latest.json"
)

_LAMBDA_FAMILY = (
    "kyle_lambda_1h",
    "kyle_lambda_24h",
    "lambda_percentile",
    "size_over_implied_depth",
    "buy_imbalance_1h",
)

_SELECT = text("""
    SELECT observation_id, trade_ts
    FROM trades
    WHERE receipt_status IN ('ok', 'partial')
      AND fill_fingerprint IS NOT NULL
    ORDER BY trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    url = args.database_url or os.environ.get("DATABASE_URL", "")
    if not url:
        return _fail("DATABASE_URL / --database-url required")
    archive = ArchiveSettings()
    report = asyncio.run(_run(url, limit=args.limit, archive=archive, rewrite=args.rewrite))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"wrote": str(out), "ok_plus_null": report["ok_plus_null"]}))
    return 0


async def _run(
    database_url: str, *, limit: int, archive: ArchiveSettings, rewrite: bool
) -> dict[str, Any]:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            rows = [
                dict(row) for row in (await session.execute(_SELECT, {"limit_n": limit})).mappings()
            ]
            census = await _census(session, rows, archive=archive, rewrite=rewrite)
            if rewrite:
                await session.commit()
            return census
    finally:
        await engine.dispose()


async def _census(
    session: AsyncSession,
    rows: Sequence[Mapping[str, Any]],
    *,
    archive: ArchiveSettings,
    rewrite: bool,
) -> dict[str, Any]:
    status_counts: dict[str, int] = dict.fromkeys(_LAMBDA_FAMILY, 0)
    gated = 0
    ok_plus_null = 0
    rebuilt = 0
    sampled = 0
    for row in rows:
        payload = await _rebuild_one(session, dict(row), archive=archive, rewrite=rewrite)
        if payload is None:
            continue
        sampled += 1
        rebuilt += int(rewrite)
        gated_row, null_row = _score_lambda(payload, status_counts)
        gated += gated_row
        ok_plus_null += null_row
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "feature_version": archive.feature_version,
        "latched_feature_version": archive.signed_flow_publish_feature_version,
        "rewrite": rewrite,
        "sampled": sampled,
        "rebuilt": rebuilt,
        "rows_with_gated_lambda": gated,
        "ok_plus_null": ok_plus_null,
        "lambda_ok_counts": status_counts,
    }


async def _rebuild_one(
    session: AsyncSession,
    row: Mapping[str, Any],
    *,
    archive: ArchiveSettings,
    rewrite: bool,
) -> dict[str, Any] | None:
    trade = await session.get(
        TradeModel,
        {"trade_ts": row["trade_ts"], "observation_id": str(row["observation_id"])},
    )
    if trade is None:
        return None
    fp = compute_fill_fingerprint(
        transaction_hash=str(trade.transaction_hash or ""),
        token_id=str(trade.token_id or ""),
        fingerprint_version=archive.fingerprint_version,
        log_index=trade.log_index,
        price=trade.price,
        size_shares=trade.size_shares,
    )
    core = await build_core_producer_result(session, trade)
    payload = merge_core_payload(
        {"strength": fp.strength},
        core_values=core.values,
        core_status=core.status,
        field_status=core.field_status,
    )
    useful = await build_useful_producer_result_for_trade(session, trade, archive=archive)
    merged = merge_useful_payload(
        payload,
        useful_values=useful.values,
        useful_status=useful.status,
        field_status=useful.field_status,
    )
    if rewrite:
        await replace_fully_enriched(
            session,
            observation_id=trade.observation_id,
            trade_ts=trade.trade_ts,
            feature_version=archive.feature_version,
            enrichment_budget_version=archive.enrichment_budget_version,
            fingerprint_version=fp.fingerprint_version,
            payload=merged,
        )
    return merged


def _str_map(value: object) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return dict(cast(Mapping[str, Any], value))


def _useful_maps(payload: Mapping[str, Any]) -> tuple[Mapping[str, Any], Mapping[str, Any]] | None:
    useful_obj: object = payload.get("useful")
    if not isinstance(useful_obj, Mapping):
        return None
    useful_map = _str_map(cast(object, useful_obj))
    fields_obj: object = useful_map.get("fields")
    statuses_obj: object = useful_map.get("field_status")
    return _str_map(fields_obj), _str_map(statuses_obj)


def _score_lambda_key(
    key: str,
    *,
    fields: Mapping[str, Any],
    statuses: Mapping[str, Any],
    ok_counts: dict[str, int],
) -> tuple[int, int]:
    status = str(statuses.get(key, ""))
    if status == "ok":
        ok_counts[key] += 1
    gated = int(status == "gated_lambda")
    ok_null = int(status == "ok" and fields.get(key) is None)
    return gated, ok_null


def _score_lambda(payload: Mapping[str, Any], ok_counts: dict[str, int]) -> tuple[int, int]:
    maps = _useful_maps(payload)
    if maps is None:
        return 0, 0
    fields, statuses = maps
    gated = 0
    ok_null = 0
    for key in _LAMBDA_FAMILY:
        gated_row, null_row = _score_lambda_key(
            key, fields=fields, statuses=statuses, ok_counts=ok_counts
        )
        gated = max(gated, gated_row)
        ok_null += null_row
    return gated, ok_null


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--rewrite", action="store_true")
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
