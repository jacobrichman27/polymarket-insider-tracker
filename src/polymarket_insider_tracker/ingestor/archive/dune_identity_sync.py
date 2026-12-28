"""Bulk Dune identity and curated exact first-funding writer."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.dune_lookup_row import (
    DUNE_EXACTNESS_REASON,
    DUNE_WRITER,
    DUNE_WRITER_SCHEMA,
    DuneLookupRow,
    curated_external_first_fund,
    parse_dune_lookup_row,
)
from polymarket_insider_tracker.ingestor.archive.evm_ids import checksum_evm_address
from polymarket_insider_tracker.ingestor.archive.funding_sync import funding_payload_current
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import DuneIdentitySyncRunModel, ProxyFundingModel

__all__ = [
    "DUNE_BATCH_SIZE",
    "DuneIdentitySyncResult",
    "DuneLookupFetcher",
    "sync_dune_identity",
]


class DuneLookupFetcher(Protocol):
    """Bulk lookup client used by identity sync."""

    async def fetch_lookup_rows(
        self, wallets: Sequence[str]
    ) -> tuple[list[dict[str, object]], str | None]:
        """Return Dune lookup rows for the given wallets."""
        ...


DUNE_BATCH_SIZE = 200
_WALLET_SQL = text("""
    SELECT DISTINCT lower(proxy_wallet) AS proxy_wallet
    FROM trades
    UNION
    SELECT DISTINCT lower(proxy_wallet) AS proxy_wallet
    FROM proxy_funding
    """)


@dataclass(frozen=True)
class DuneIdentitySyncResult:
    """Counts from one bulk identity sync."""

    run_id: str
    wallets_requested: int
    rows_read: int
    rows_written: int
    credits_used: str | None
    watermark: str | None


async def sync_dune_identity(
    session: AsyncSession,
    client: DuneLookupFetcher,
    *,
    wallets: Sequence[str] | None = None,
    batch_size: int = DUNE_BATCH_SIZE,
) -> DuneIdentitySyncResult:
    """Pull Dune lookup rows for local wallets and append changed proxy_funding versions."""
    started = datetime.now(UTC)
    run_id = uuid4().hex
    requested = list(wallets) if wallets is not None else await _local_wallets(session)
    rows_read = 0
    rows_written = 0
    credits: str | None = None
    watermark: str | None = None
    try:
        for batch in _batches(requested, batch_size):
            raw_rows, batch_credits = await client.fetch_lookup_rows(batch)
            credits = batch_credits or credits
            rows_read += len(raw_rows)
            written, batch_mark = await _write_rows(session, raw_rows, known_at=started)
            rows_written += written
            watermark = _later_mark(watermark, batch_mark)
        await _record_run(
            session,
            run_id=run_id,
            started=started,
            status="ok",
            rows_read=rows_read,
            rows_written=rows_written,
            credits=credits,
            watermark=watermark,
        )
    except Exception:
        await _record_run(
            session,
            run_id=run_id,
            started=started,
            status="failed",
            rows_read=rows_read,
            rows_written=rows_written,
            credits=credits,
            watermark=watermark,
        )
        raise
    return DuneIdentitySyncResult(
        run_id=run_id,
        wallets_requested=len(requested),
        rows_read=rows_read,
        rows_written=rows_written,
        credits_used=credits,
        watermark=watermark,
    )


async def _local_wallets(session: AsyncSession) -> list[str]:
    result = await session.execute(_WALLET_SQL)
    wallets: list[str] = []
    for row in result:
        address = _normalized_wallet(row[0])
        if address is not None:
            wallets.append(address)
    return wallets


async def _write_rows(
    session: AsyncSession, raw_rows: Sequence[object], *, known_at: datetime
) -> tuple[int, str | None]:
    written = 0
    watermark: str | None = None
    for raw in raw_rows:
        parsed = parse_dune_lookup_row(raw)
        if parsed is None:
            continue
        watermark = _later_mark(watermark, _mark(parsed.wallet_created_at))
        if await _append_if_changed(session, parsed, known_at=known_at):
            written += 1
    await session.flush()
    return written, watermark


async def _append_if_changed(
    session: AsyncSession, row: DuneLookupRow, *, known_at: datetime
) -> bool:
    prior = await _latest_funding(session, row.proxy_wallet)
    model = _overlay_row(row, prior, known_at=known_at)
    if prior is not None and _same_facts(prior, model):
        return False
    session.add(model)
    return True


def _overlay_row(
    row: DuneLookupRow, prior: ProxyFundingModel | None, *, known_at: datetime
) -> ProxyFundingModel:
    payload = _overlay_payload(row, prior)
    status, source, exact = _funding_fields(row, prior)
    return ProxyFundingModel(
        proxy_wallet=row.proxy_wallet,
        known_at=known_at,
        funding_lookup_status=status,
        funding_source=source,
        owner_address=row.owner_address,
        wallet_type=row.wallet_type or (None if prior is None else prior.wallet_type),
        wallet_created_at=row.wallet_created_at
        or (None if prior is None else prior.wallet_created_at),
        first_funding_exact=exact,
        payload=payload,
    )


def _funding_fields(
    row: DuneLookupRow, prior: ProxyFundingModel | None
) -> tuple[str, str | None, bool | None]:
    if curated_external_first_fund(row):
        return "hit", DUNE_WRITER, True
    if prior is None:
        return "pending", None, None
    return prior.funding_lookup_status, prior.funding_source, prior.first_funding_exact


def _overlay_payload(row: DuneLookupRow, prior: ProxyFundingModel | None) -> dict[str, object]:
    payload = _prior_payload(prior)
    payload["dune_writer"] = DUNE_WRITER
    payload["dune_table"] = DUNE_WRITER_SCHEMA
    _stamp_protocol_sidecar(payload, row)
    if not curated_external_first_fund(row):
        return _identity_only_payload(payload, prior)
    _stamp_curated_first_fund(payload, row)
    _stamp_dune_schema_if_needed(payload, prior)
    return payload


def _stamp_protocol_sidecar(payload: dict[str, object], row: DuneLookupRow) -> None:
    if row.protocol_first_funder is not None:
        payload["dune_protocol_first_funder"] = row.protocol_first_funder


def _identity_only_payload(
    payload: dict[str, object], prior: ProxyFundingModel | None
) -> dict[str, object]:
    if prior is None:
        payload["writer"] = DUNE_WRITER
        payload["writer_schema"] = DUNE_WRITER_SCHEMA
    return payload


def _stamp_curated_first_fund(payload: dict[str, object], row: DuneLookupRow) -> None:
    if payload.get("first_funded_tx_hash") != row.first_funded_tx_hash:
        payload.pop("funding_route", None)
    payload["first_funder"] = row.first_funder
    payload["first_funded_at"] = (
        None if row.first_funded_at is None else row.first_funded_at.isoformat()
    )
    payload["first_funded_tx_hash"] = row.first_funded_tx_hash
    payload["exactness_reason"] = DUNE_EXACTNESS_REASON


def _stamp_dune_schema_if_needed(
    payload: dict[str, object], prior: ProxyFundingModel | None
) -> None:
    if prior is None or not funding_payload_current(prior.payload):
        payload["writer"] = DUNE_WRITER
        payload["writer_schema"] = DUNE_WRITER_SCHEMA


def _prior_payload(prior: ProxyFundingModel | None) -> dict[str, object]:
    if prior is None:
        return {}
    mapping = json_object(prior.payload)
    return {} if mapping is None else dict(mapping)


async def _latest_funding(session: AsyncSession, proxy_wallet: str) -> ProxyFundingModel | None:
    result = await session.execute(
        select(ProxyFundingModel)
        .where(ProxyFundingModel.proxy_wallet == proxy_wallet)
        .order_by(ProxyFundingModel.known_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _same_facts(prior: ProxyFundingModel, model: ProxyFundingModel) -> bool:
    return (
        prior.owner_address == model.owner_address
        and prior.wallet_type == model.wallet_type
        and prior.wallet_created_at == model.wallet_created_at
        and prior.first_funding_exact == model.first_funding_exact
        and prior.funding_lookup_status == model.funding_lookup_status
        and prior.funding_source == model.funding_source
        and _first_funder(prior.payload) == _first_funder(model.payload)
    )


def _first_funder(payload: object | None) -> str | None:
    mapping = json_object(payload)
    if mapping is None:
        return None
    raw = mapping.get("first_funder")
    return raw.lower() if isinstance(raw, str) else None


async def _record_run(
    session: AsyncSession,
    *,
    run_id: str,
    started: datetime,
    status: str,
    rows_read: int,
    rows_written: int,
    credits: str | None,
    watermark: str | None,
) -> None:
    session.add(
        DuneIdentitySyncRunModel(
            run_id=run_id,
            started_at=started,
            finished_at=datetime.now(UTC),
            status=status,
            rows_read=rows_read,
            rows_written=rows_written,
            credits_used=credits,
            watermark=watermark,
            detail={"table": DUNE_WRITER_SCHEMA},
        )
    )
    await session.flush()


def _batches(wallets: Sequence[str], batch_size: int) -> list[list[str]]:
    size = max(1, batch_size)
    return [list(wallets[index : index + size]) for index in range(0, len(wallets), size)]


def _normalized_wallet(raw: object) -> str | None:
    checksum = checksum_evm_address(raw)
    if checksum is None:
        return None
    return str(checksum).lower()


def _mark(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _later_mark(current: str | None, candidate: str | None) -> str | None:
    if candidate is None:
        return current
    if current is None or candidate > current:
        return candidate
    return current
