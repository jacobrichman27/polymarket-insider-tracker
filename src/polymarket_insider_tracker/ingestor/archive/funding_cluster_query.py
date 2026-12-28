"""Load exact first-funder cohorts from versioned proxy_funding rows."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from polymarket_insider_tracker.ingestor.archive.funding_route import is_routed_funding
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import ProxyFundingModel

__all__ = [
    "exact_funder_cohort_async",
    "exact_funder_cohort_sync",
    "payload_first_funder",
]

_SyncConn = Connection | Session


def _cohort_select(trade_ts: datetime) -> Select[tuple[ProxyFundingModel]]:
    _ = trade_ts
    return (
        select(ProxyFundingModel)
        .where(ProxyFundingModel.first_funding_exact.is_(True))
        .order_by(ProxyFundingModel.proxy_wallet.asc(), ProxyFundingModel.known_at.desc())
    )


async def exact_funder_cohort_async(
    session: AsyncSession, *, funder: str, trade_ts: datetime
) -> list[str]:
    rows = await session.execute(_cohort_select(trade_ts))
    return _cohort_from_rows(rows.scalars().all(), funder=funder, trade_ts=trade_ts)


def exact_funder_cohort_sync(conn: _SyncConn, *, funder: str, trade_ts: datetime) -> list[str]:
    rows = conn.execute(_cohort_select(trade_ts))
    return _cohort_from_rows(rows.scalars().all(), funder=funder, trade_ts=trade_ts)


def payload_first_funder(payload: object | None) -> str | None:
    mapping = json_object(payload)
    if mapping is None:
        return None
    raw = mapping.get("first_funder")
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    return text if text else None


def _cohort_from_rows(
    rows: Sequence[ProxyFundingModel], *, funder: str, trade_ts: datetime
) -> list[str]:
    want = funder.strip().lower()
    return [
        wallet
        for wallet, row in _latest_by_wallet(rows, trade_ts=trade_ts).items()
        if _row_in_cohort(row, want=want, trade_ts=trade_ts)
    ]


def _latest_by_wallet(
    rows: Sequence[ProxyFundingModel], *, trade_ts: datetime
) -> dict[str, ProxyFundingModel]:
    latest: dict[str, ProxyFundingModel] = {}
    for row in rows:
        if row.proxy_wallet in latest:
            continue
        if not _event_before_trade(row.payload, trade_ts):
            continue
        latest[row.proxy_wallet] = row
    return latest


def _row_in_cohort(row: ProxyFundingModel, *, want: str, trade_ts: datetime) -> bool:
    if payload_first_funder(row.payload) != want or is_routed_funding(row.payload):
        return False
    return _event_before_trade(row.payload, trade_ts)


def _event_before_trade(payload: object | None, trade_ts: datetime) -> bool:
    funded = _parse_funded_at(payload)
    return funded is not None and funded < trade_ts


def _parse_funded_at(payload: object | None) -> datetime | None:
    mapping = json_object(payload)
    if mapping is None:
        return None
    raw = mapping.get("first_funded_at")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        funded = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if funded.tzinfo is None:
        return funded.replace(tzinfo=UTC)
    return funded
