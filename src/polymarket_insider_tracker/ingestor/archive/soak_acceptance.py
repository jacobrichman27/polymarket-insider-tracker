"""Fixed before-start and after-stop checks for a featuring soak."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import Connection, create_engine, func, select

from polymarket_insider_tracker.ingestor.archive.funding_logs_endpoint import (
    select_funding_logs_rpc_url,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.database_url import normalize_database_url
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    EnrichmentWorkItemModel,
    ProxyFundingModel,
)

__all__ = [
    "after_stop_report",
    "before_start_report",
    "main",
    "probe_funding_logs_provider",
]

_COMPLETED_FUNDING = ("hit", "miss", "ok")


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def probe_funding_logs_provider(
    env: Mapping[str, str], *, client: httpx.Client | None = None
) -> dict[str, Any]:
    """Ask the funding log provider for its head block. Only the host is reported."""
    primary = env.get("POLYGON_RPC_URL", "")
    if not primary:
        return {"ok": False, "host": None, "error": "POLYGON_RPC_URL unset"}
    url = select_funding_logs_rpc_url(
        primary,
        env.get("POLYGON_FALLBACK_RPC_URL") or None,
        dedicated=env.get("ARCHIVE_FUNDING_LOGS_RPC_URL", "").strip() or None,
    )
    host = urlsplit(url).hostname
    try:
        if client is not None:
            block = _head_block(client, url)
        else:
            with httpx.Client(timeout=10.0) as owned:
                block = _head_block(owned, url)
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        return {"ok": False, "host": host, "error": type(exc).__name__}
    return {"ok": True, "host": host, "head_block": block}


def _head_block(client: httpx.Client, url: str) -> int:
    response = client.post(
        url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}
    )
    response.raise_for_status()
    body = json_object(response.json()) or {}
    result = body.get("result")
    if not isinstance(result, str):
        raise ValueError("eth_blockNumber returned no block")
    return int(result, 16)


def _queue_groups(conn: Connection, now: datetime) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        select(
            EnrichmentWorkItemModel.trigger,
            EnrichmentWorkItemModel.status,
            func.count(),
            func.min(EnrichmentWorkItemModel.enqueued_at),
        )
        .where(EnrichmentWorkItemModel.status.in_(("pending", "running")))
        .group_by(EnrichmentWorkItemModel.trigger, EnrichmentWorkItemModel.status)
    ).all()
    groups: dict[str, dict[str, Any]] = {}
    for trigger, status, count, oldest in rows:
        group = groups.setdefault(str(trigger), {"pending": 0, "running": 0})
        group[str(status)] = int(count)
        if status == "pending":
            waited = _utc(oldest)
            group["oldest_enqueued_at"] = waited.isoformat()
            group["oldest_wait_seconds"] = int((_utc(now) - waited).total_seconds())
    return groups


def before_start_report(
    conn: Connection,
    env: Mapping[str, str],
    *,
    now: datetime,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    return {
        "funding_logs_provider": probe_funding_logs_provider(env, client=client),
        "leftover_queue": _queue_groups(conn, now),
    }


def _funding_share(conn: Connection, mark: datetime) -> dict[str, Any]:
    rows = conn.execute(
        select(ProxyFundingModel.funding_lookup_status, func.count())
        .where(ProxyFundingModel.known_at >= mark)
        .group_by(ProxyFundingModel.funding_lookup_status)
    ).all()
    counts = {str(status): int(count) for status, count in rows}
    total = sum(counts.values())
    completed = sum(counts.get(status, 0) for status in _COMPLETED_FUNDING)
    return {
        "scans": total,
        "completed": completed,
        "completed_share": round(completed / total, 4) if total else None,
        "by_status": counts,
    }


def _walks_per_wallet(conn: Connection, mark: datetime) -> dict[str, Any]:
    per_wallet = (
        select(func.count().label("walks"))
        .where(ArchiveWalletModel.known_at >= mark)
        .group_by(ArchiveWalletModel.proxy_wallet)
        .subquery()
    )
    wallets, walks, most = conn.execute(
        select(func.count(), func.sum(per_wallet.c.walks), func.max(per_wallet.c.walks))
    ).one()
    repeated = conn.execute(
        select(func.count()).select_from(per_wallet).where(per_wallet.c.walks > 1)
    ).scalar_one()
    total_walks = int(walks or 0)
    return {
        "wallets": int(wallets),
        "walks": total_walks,
        "mean": round(total_walks / wallets, 3) if wallets else None,
        "max": int(most or 0),
        "wallets_walked_more_than_once": int(repeated),
    }


def after_stop_report(conn: Connection, *, mark: datetime, now: datetime) -> dict[str, Any]:
    return {
        "queue": _queue_groups(conn, now),
        "funding": _funding_share(conn, mark),
        "hydrate_walks": _walks_per_wallet(conn, mark),
    }


def _report_from_env(phase: str, mark: str | None) -> dict[str, Any]:
    engine = create_engine(normalize_database_url(os.environ["DATABASE_URL"]))
    now = datetime.now(UTC)
    try:
        with engine.connect() as conn:
            if phase == "before":
                return before_start_report(conn, os.environ, now=now)
            start = datetime.fromisoformat(str(mark).replace("Z", "+00:00"))
            return after_stop_report(conn, mark=start, now=now)
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("before", "after"))
    parser.add_argument("--mark")
    args = parser.parse_args(argv)
    try:
        report = _report_from_env(args.phase, args.mark)
    except Exception as exc:
        # Exception text can carry connection details, so report only its type.
        report = {"error": type(exc).__name__}
    print(json.dumps({"soak_acceptance": args.phase, **report}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
