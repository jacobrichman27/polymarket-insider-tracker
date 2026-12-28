#!/usr/bin/env python3
"""Requeue funding-miss featured rows and measure cluster-field conversion.

Disposable-only workflow:
1) select featured rows with funding miss/failure states
2) reset funding arm to ``not_attempted`` and enqueue retry work
3) optionally drain N work items with live runners
4) write before/after cluster population report under evidence

Requires ``--i-am-using-disposable-db``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from polymarket_insider_tracker.config import ArchiveSettings, get_settings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmRunner
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupRunner
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.receipt_decode import ReceiptFetcher
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import HydrateJsonFetcher
from polymarket_insider_tracker.storage.database import create_async_db_engine
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository


@dataclass(frozen=True)
class _DrainFetchers:
    fetch_receipt: ReceiptFetcher
    fetch_hydrate_json: HydrateJsonFetcher
    fetch_funding: FundingLookupRunner


def _updated(result: object) -> bool:
    return isinstance(result, CursorResult) and int(result.rowcount or 0) > 0


_EVIDENCE = (
    Path(__file__).resolve().parents[1] / "specs" / "010-featured-core-features" / "evidence"
)

_SELECT_CANDIDATES = text("""
    SELECT observation_id, trade_ts, funding_lookup_status, notional_usdc
    FROM trades
    WHERE featuring_reason = 'eligible'
      AND notional_usdc >= :min_notional
      AND funding_lookup_status IN ('miss', 'failed', 'pending', 'skipped_budget')
    ORDER BY trade_ts DESC
    LIMIT :limit_n
    """)

_SELECT_CANDIDATES_ONE_PER_WALLET = text("""
    SELECT DISTINCT ON (proxy_wallet)
      observation_id, trade_ts, funding_lookup_status, notional_usdc
    FROM trades
    WHERE featuring_reason = 'eligible'
      AND notional_usdc >= :min_notional
      AND funding_lookup_status IN ('miss', 'failed', 'pending', 'skipped_budget')
    ORDER BY proxy_wallet, trade_ts DESC
    LIMIT :limit_n
    """)

_RESET_FUNDING_ARM = text("""
    UPDATE trades
    SET funding_lookup_status = 'not_attempted'
    WHERE observation_id = :observation_id
      AND trade_ts = :trade_ts
    """)

_REOPEN_RETRY = text("""
    UPDATE enrichment_work_items
    SET status = 'pending',
        started_at = NULL,
        finished_at = NULL,
        last_error = NULL,
        enqueued_at = :enqueued_at
    WHERE observation_id = :observation_id
      AND trade_ts = :trade_ts
      AND enrichment_budget_version = :budget
      AND trigger = 'retry'
      AND status IN ('completed', 'abandoned', 'running')
    """)

_TRADE_STATUS_BY_KEY = text("""
    SELECT funding_lookup_status
    FROM trades
    WHERE observation_id = :observation_id
      AND trade_ts = :trade_ts
    """)

_FEATURE_ROW_BY_KEY = text("""
    SELECT payload, order_as_of_contract
    FROM trade_features
    WHERE observation_id = :observation_id
      AND trade_ts = :trade_ts
      AND payload -> 'core' IS NOT NULL
      AND order_as_of_contract IN ('fully_enriched', 'live_as_of')
    ORDER BY
      CASE order_as_of_contract
        WHEN 'fully_enriched' THEN 0
        WHEN 'live_as_of' THEN 1
        ELSE 2
      END,
      materialized_at DESC
    LIMIT 1
    """)


@dataclass(frozen=True)
class _Candidate:
    observation_id: str
    trade_ts: datetime
    initial_funding_status: str | None
    notional_usdc: str | None


@dataclass(frozen=True)
class _ClusterView:
    funding_lookup_status: str | None
    funding_cluster_id: object | None
    wallets_same_first_funder: object | None
    cluster_status: str | None
    fanout_status: str | None
    surface: str | None


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    database_url = args.database_url or os.environ.get("DATABASE_URL", "")
    if not database_url:
        return _fail("DATABASE_URL / --database-url required")
    return asyncio.run(_run(database_url=database_url, args=args))


async def _run(*, database_url: str, args: argparse.Namespace) -> int:
    engine = create_async_db_engine(database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    archive = ArchiveSettings()
    try:
        async with factory() as session:
            candidates = await _load_candidates(
                session,
                limit=args.limit,
                min_notional=args.min_notional_usdc,
                one_per_wallet=args.one_per_wallet,
            )
            if not candidates:
                print("candidates=0")
                return 0
            before = await _snapshot_cluster_views(session, candidates)
            print(
                f"candidates={len(candidates)} dry_run={args.dry_run} "
                f"one_per_wallet={args.one_per_wallet}"
            )
            enqueued = 0
            if not args.dry_run:
                enqueued = await _requeue(session, candidates, archive=archive)
                await session.commit()
            processed = 0
            if not args.dry_run and args.process_limit > 0:
                processed = await _drain(engine, limit=args.process_limit)
            async with factory() as after_session:
                after = await _snapshot_cluster_views(after_session, candidates)
            report = _build_report(
                candidates=candidates,
                before=before,
                after=after,
                enqueued=enqueued,
                processed=processed,
                min_notional=args.min_notional_usdc,
                dry_run=args.dry_run,
            )
            path = _write_receipt(report)
            print(
                f"wrote {path} requeued={enqueued} processed={processed} "
                f"cluster_populated_before={report['summary']['cluster_populated_before']} "
                f"cluster_populated_after={report['summary']['cluster_populated_after']}"
            )
            return 0
    finally:
        await engine.dispose()


async def _load_candidates(
    session: AsyncSession, *, limit: int, min_notional: float, one_per_wallet: bool
) -> list[_Candidate]:
    query = _SELECT_CANDIDATES_ONE_PER_WALLET if one_per_wallet else _SELECT_CANDIDATES
    rows = (
        await session.execute(query, {"limit_n": limit, "min_notional": min_notional})
    ).mappings()
    out: list[_Candidate] = []
    for row in rows:
        out.append(
            _Candidate(
                observation_id=str(row["observation_id"]),
                trade_ts=row["trade_ts"],
                initial_funding_status=_to_opt_str(row.get("funding_lookup_status")),
                notional_usdc=_to_opt_str(row.get("notional_usdc")),
            )
        )
    return out


async def _snapshot_cluster_views(
    session: AsyncSession, candidates: Sequence[_Candidate]
) -> dict[tuple[str, datetime], _ClusterView]:
    views: dict[tuple[str, datetime], _ClusterView] = {}
    for candidate in candidates:
        trade_status_row = (
            (
                await session.execute(
                    _TRADE_STATUS_BY_KEY,
                    {"observation_id": candidate.observation_id, "trade_ts": candidate.trade_ts},
                )
            )
            .mappings()
            .first()
        )
        funding_lookup_status = None
        if trade_status_row is not None:
            funding_lookup_status = _to_opt_str(trade_status_row.get("funding_lookup_status"))
        row = (
            (
                await session.execute(
                    _FEATURE_ROW_BY_KEY,
                    {"observation_id": candidate.observation_id, "trade_ts": candidate.trade_ts},
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            views[(candidate.observation_id, candidate.trade_ts)] = _ClusterView(
                funding_lookup_status=funding_lookup_status,
                funding_cluster_id=None,
                wallets_same_first_funder=None,
                cluster_status=None,
                fanout_status=None,
                surface=None,
            )
            continue
        payload = row.get("payload")
        surface = _to_opt_str(row.get("order_as_of_contract"))
        fields = _core_map(payload, "fields")
        statuses = _core_map(payload, "field_status")
        views[(candidate.observation_id, candidate.trade_ts)] = _ClusterView(
            funding_lookup_status=funding_lookup_status,
            funding_cluster_id=fields.get("funding_cluster_id"),
            wallets_same_first_funder=fields.get("wallets_same_first_funder"),
            cluster_status=_to_opt_str(statuses.get("funding_cluster_id")),
            fanout_status=_to_opt_str(statuses.get("wallets_same_first_funder")),
            surface=surface,
        )
    return views


async def _requeue(
    session: AsyncSession, candidates: Sequence[_Candidate], *, archive: ArchiveSettings
) -> int:
    repo = FeaturingEnrichmentRepository(session)
    now = datetime.now(UTC)
    budget = archive.enrichment_budget_version
    enqueued = 0
    for candidate in candidates:
        params = {"observation_id": candidate.observation_id, "trade_ts": candidate.trade_ts}
        await session.execute(_RESET_FUNDING_ARM, params)
        created = await repo.enqueue_rematerialize(
            observation_id=candidate.observation_id,
            trade_ts=candidate.trade_ts,
            enrichment_budget_version=budget,
            enqueued_at=now,
        )
        if created is not None:
            enqueued += 1
            continue
        reopened = await session.execute(
            _REOPEN_RETRY,
            {
                **params,
                "budget": budget,
                "enqueued_at": now,
            },
        )
        if _updated(reopened):
            enqueued += 1
    await session.flush()
    return enqueued


async def _drain(engine: AsyncEngine, *, limit: int) -> int:
    from polymarket_insider_tracker.ingestor.archive.enrichment_arms import default_arm_runners
    from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
        build_transfer_funding_runner,
    )
    from polymarket_insider_tracker.ingestor.archive.receipt_decode import (
        build_http_receipt_fetcher,
    )
    from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
        build_http_hydrate_fetcher,
    )

    settings = get_settings()
    runners = default_arm_runners()
    fetchers = _DrainFetchers(
        fetch_receipt=build_http_receipt_fetcher(str(settings.polygon.rpc_url)),
        fetch_hydrate_json=build_http_hydrate_fetcher(),
        fetch_funding=build_transfer_funding_runner(
            str(settings.polygon.rpc_url),
            logs_rpc_url=settings.archive.dedicated_funding_logs_url,
        ),
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    archive = ArchiveSettings()
    processed = 0
    for _ in range(limit):
        if not await _drain_one(factory, archive=archive, runners=runners, fetchers=fetchers):
            break
        processed += 1
    return processed


async def _drain_one(
    factory: async_sessionmaker[AsyncSession],
    *,
    archive: ArchiveSettings,
    runners: dict[str, ArmRunner],
    fetchers: _DrainFetchers,
) -> bool:
    from polymarket_insider_tracker.ingestor.archive.enrichment import enrich_work_item

    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        work = await repo.claim_next_pending(now=datetime.now(UTC))
        if work is None:
            return False
        result = await enrich_work_item(
            session,
            work,
            archive=archive,
            runners=runners,
            fetch_receipt=fetchers.fetch_receipt,
            fetch_hydrate_json=fetchers.fetch_hydrate_json,
            fetch_funding=fetchers.fetch_funding,
        )
        finished = datetime.now(UTC)
        if result.trade_missing:
            await repo.abandon_work(work.work_id, finished_at=finished, last_error="trade_missing")
        else:
            await repo.complete_work(work.work_id, finished_at=finished)
        await session.commit()
        return True


def _build_report(
    *,
    candidates: Sequence[_Candidate],
    before: Mapping[tuple[str, datetime], _ClusterView],
    after: Mapping[tuple[str, datetime], _ClusterView],
    enqueued: int,
    processed: int,
    min_notional: float,
    dry_run: bool,
) -> dict[str, Any]:
    funding_before: Counter[str] = Counter()
    funding_after: Counter[str] = Counter()
    cluster_status_before: Counter[str] = Counter()
    cluster_status_after: Counter[str] = Counter()
    sample: list[dict[str, Any]] = []
    tally = _ClusterTally()
    for candidate in candidates:
        key = (candidate.observation_id, candidate.trade_ts)
        _tally_candidate(tally, before[key], after[key])
        _count_statuses(
            before[key],
            after[key],
            funding_before,
            funding_after,
            cluster_status_before,
            cluster_status_after,
        )
        _maybe_sample(sample, candidate, before[key], after[key])
    total = len(candidates)
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "dry_run" if dry_run else "live",
        "min_notional_usdc": min_notional,
        "candidate_count": total,
        "requeued": enqueued,
        "processed": processed,
        "summary": {
            "cluster_populated_before": tally.cluster_before,
            "cluster_populated_after": tally.cluster_after,
            "cluster_populated_delta": tally.cluster_after - tally.cluster_before,
            "cluster_populated_rate_before": _ratio(tally.cluster_before, total),
            "cluster_populated_rate_after": _ratio(tally.cluster_after, total),
            "fanout_populated_before": tally.fanout_before,
            "fanout_populated_after": tally.fanout_after,
            "fanout_populated_delta": tally.fanout_after - tally.fanout_before,
            "new_cluster_conversions": tally.converted_cluster,
        },
        "funding_lookup_status_counts_before": dict(funding_before),
        "funding_lookup_status_counts_after": dict(funding_after),
        "cluster_field_status_counts_before": dict(cluster_status_before),
        "cluster_field_status_counts_after": dict(cluster_status_after),
        "sample_cluster_changes": sample,
        "notes": [
            "Candidates selected from featured rows where funding arm is non-hit.",
            "Cluster conversion measured from stored core fields on preferred fully_enriched/live_as_of.",
            "Use with disposable scratch DB only.",
        ],
    }


def _write_receipt(report: Mapping[str, Any]) -> Path:
    _EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = _EVIDENCE / f"funding-cluster-backfill-{stamp}.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return path


@dataclass
class _ClusterTally:
    cluster_before: int = 0
    cluster_after: int = 0
    fanout_before: int = 0
    fanout_after: int = 0
    converted_cluster: int = 0


def _tally_candidate(tally: _ClusterTally, before: _ClusterView, after: _ClusterView) -> None:
    tally.cluster_before += int(before.funding_cluster_id is not None)
    tally.cluster_after += int(after.funding_cluster_id is not None)
    tally.fanout_before += int(before.wallets_same_first_funder is not None)
    tally.fanout_after += int(after.wallets_same_first_funder is not None)
    if before.funding_cluster_id is None and after.funding_cluster_id is not None:
        tally.converted_cluster += 1


def _count_statuses(
    before: _ClusterView,
    after: _ClusterView,
    funding_before: Counter[str],
    funding_after: Counter[str],
    cluster_status_before: Counter[str],
    cluster_status_after: Counter[str],
) -> None:
    funding_before[_counter_key(before.funding_lookup_status)] += 1
    funding_after[_counter_key(after.funding_lookup_status)] += 1
    cluster_status_before[_counter_key(before.cluster_status)] += 1
    cluster_status_after[_counter_key(after.cluster_status)] += 1


def _maybe_sample(
    sample: list[dict[str, Any]],
    candidate: _Candidate,
    before: _ClusterView,
    after: _ClusterView,
) -> None:
    if len(sample) >= 25 or before.funding_cluster_id == after.funding_cluster_id:
        return
    sample.append(
        {
            "observation_id": candidate.observation_id,
            "trade_ts": candidate.trade_ts.isoformat(),
            "notional_usdc": candidate.notional_usdc,
            "initial_funding_status": candidate.initial_funding_status,
            "before": _cluster_view_dict(before),
            "after": _cluster_view_dict(after),
        }
    )


def _cluster_view_dict(view: _ClusterView) -> dict[str, Any]:
    return {
        "funding_lookup_status": view.funding_lookup_status,
        "funding_cluster_id": view.funding_cluster_id,
        "wallets_same_first_funder": view.wallets_same_first_funder,
        "cluster_status": view.cluster_status,
        "fanout_status": view.fanout_status,
        "surface": view.surface,
    }


def _core_map(payload: object, key: str) -> dict[str, object]:
    mapping = json_object(payload)
    if mapping is None:
        return {}
    core = json_object(mapping.get("core"))
    if core is None:
        return {}
    value = json_object(core.get(key))
    return {} if value is None else value


def _to_opt_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def _counter_key(value: str | None) -> str:
    if value is None or value == "":
        return "null"
    return value


def _ratio(part: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(part / total, 6)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--min-notional-usdc", type=float, default=5000.0)
    parser.add_argument("--process-limit", type=int, default=0)
    parser.add_argument(
        "--one-per-wallet",
        action="store_true",
        help="Prefer one funding retry candidate per wallet to reduce duplicate transfer scans.",
    )
    return parser


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
