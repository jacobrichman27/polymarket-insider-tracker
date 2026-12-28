"""Proxy funding arm: Transfer-log lookup with honest stub fallback."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import ProxyFundingModel

__all__ = [
    "FAILURE_COOLDOWN_SECS",
    "SCAN_HORIZON_KEY",
    "FundingLookupResult",
    "FundingLookupRunner",
    "WRITER_SCHEMA_CURRENT",
    "append_proxy_funding",
    "funding_dim_blocks_reuse",
    "funding_payload_current",
    "funding_payload_scan_incomplete",
    "is_stub_funding_payload",
    "run_funding_arm",
]

_STUB_WRITER = "transfer_logs_stub"
_SUCCESS = frozenset({"hit", "miss", "partial", "ok"})
WRITER_SCHEMA_CURRENT = "transfer_logs_v4"
# Fill time the scan was anchored on.
SCAN_HORIZON_KEY = "scan_horizon_at"
FAILURE_COOLDOWN_SECS = 30 * 60

FundingLookupRunner = Callable[[ArmContext], Awaitable["FundingLookupResult"]]


@dataclass(frozen=True)
class FundingLookupResult:
    status: str
    funding_source: str | None
    first_funding_exact: bool | None
    payload: dict[str, Any]
    owner_address: str | None = None
    first_funder: str | None = None
    first_funded_at: datetime | None = None
    last_funder: str | None = None
    last_deposit_at: datetime | None = None
    last_deposit_usdc: str | None = None
    wallet_created_at: datetime | None = None
    wallet_type: str | None = None


async def run_funding_arm(context: ArmContext) -> str:
    """Transfer-log lookup when a runner is injected; else honest pending stub."""
    latest = await _latest_funding(context)
    existing = await _covering_funding(context, latest)
    can_upgrade = context.fetch_funding is not None
    reused = await _reuse_or_defer_funding(context, existing, can_upgrade=can_upgrade)
    if reused is not None:
        return reused
    if context.fetch_funding is None:
        return await _pending_stub(context, latest)
    cooling = _failure_cooldown_status(latest, existing)
    if cooling is not None:
        return cooling
    if not context.ledger.can_spend_rpc():
        return "skipped_budget"
    return await _lookup_and_append(context, latest)


async def _pending_stub(context: ArmContext, latest: ProxyFundingModel | None) -> str:
    if latest is not None and _reusable_funding(latest, can_upgrade=False):
        return latest.funding_lookup_status
    await append_proxy_funding(
        context,
        status="pending",
        funding_source=None,
        first_funding_exact=None,
        payload={"writer": _STUB_WRITER},
        prior=latest,
    )
    return "pending"


def _failure_cooldown_status(
    latest: ProxyFundingModel | None, existing: ProxyFundingModel | None
) -> str | None:
    """Hold off a rescan after a recent incomplete scan of this wallet."""
    if latest is None or not _within_failure_cooldown(latest):
        return None
    if _incomplete_partial(latest):
        return (existing or latest).funding_lookup_status
    if existing is not None and _creation_only_upgrade(existing):
        return existing.funding_lookup_status
    return None


def _incomplete_partial(row: ProxyFundingModel) -> bool:
    return row.funding_lookup_status == "partial" and funding_payload_scan_incomplete(row.payload)


def _within_failure_cooldown(row: ProxyFundingModel) -> bool:
    elapsed = (datetime.now(UTC) - _as_utc(row.known_at)).total_seconds()
    return elapsed < FAILURE_COOLDOWN_SECS


async def _reuse_or_defer_funding(
    context: ArmContext, existing: ProxyFundingModel | None, *, can_upgrade: bool
) -> str | None:
    if existing is None:
        return None
    if _reusable_funding(existing, can_upgrade=can_upgrade):
        return existing.funding_lookup_status
    if await _defer_creation_rescan(context, existing):
        return existing.funding_lookup_status
    return None


async def _lookup_and_append(context: ArmContext, existing: ProxyFundingModel | None) -> str:
    assert context.fetch_funding is not None
    result = await context.fetch_funding(context)
    payload = dict(result.payload)
    payload.setdefault(SCAN_HORIZON_KEY, _as_utc(context.trade.trade_ts).isoformat())
    written = await append_proxy_funding(
        context,
        status=result.status,
        funding_source=result.funding_source,
        first_funding_exact=result.first_funding_exact,
        payload=payload,
        owner_address=result.owner_address,
        wallet_created_at=result.wallet_created_at,
        wallet_type=result.wallet_type,
        prior=existing,
    )
    covering = await _covering_funding(context, written)
    return result.status if covering is None else covering.funding_lookup_status


async def append_proxy_funding(
    context: ArmContext,
    *,
    status: str,
    funding_source: str | None,
    first_funding_exact: bool | None,
    payload: dict[str, Any] | None = None,
    owner_address: str | None = None,
    wallet_created_at: datetime | None = None,
    wallet_type: str | None = None,
    prior: ProxyFundingModel | None = None,
) -> ProxyFundingModel:
    model = ProxyFundingModel(
        proxy_wallet=context.trade.proxy_wallet,
        known_at=datetime.now(UTC),
        funding_lookup_status=status,
        funding_source=funding_source,
        owner_address=_carry(owner_address, None if prior is None else prior.owner_address),
        wallet_type=_carry(wallet_type, None if prior is None else prior.wallet_type),
        wallet_created_at=_carry(
            wallet_created_at, None if prior is None else prior.wallet_created_at
        ),
        first_funding_exact=first_funding_exact,
        payload=payload if payload is not None else {"writer": _STUB_WRITER},
    )
    context.session.add(model)
    await context.session.flush()
    return model


def _carry(primary: Any, fallback: Any) -> Any:
    return fallback if primary is None else primary


def is_stub_funding_payload(payload: object | None) -> bool:
    mapping = json_object(payload)
    return mapping is not None and mapping.get("writer") == _STUB_WRITER


def _dune_identity_row(payload: object | None) -> bool:
    mapping = json_object(payload)
    if mapping is None:
        return False
    return mapping.get("dune_writer") == "dune" or mapping.get("writer") == "dune"


def funding_payload_current(payload: object | None) -> bool:
    """True when a non-stub funding payload includes the current Transfer schema marker."""
    mapping = json_object(payload)
    if is_stub_funding_payload(payload) or mapping is None:
        return False
    return mapping.get("writer_schema") == WRITER_SCHEMA_CURRENT


def funding_payload_scan_incomplete(payload: object | None) -> bool:
    """True when a Transfer scan stopped early (RPC/page cap) or pruned history."""
    mapping = json_object(payload)
    if mapping is None:
        return False
    return mapping.get("truncated") is True or mapping.get("pruned") is True


_SETTLED_WITHOUT_CREATION = frozenset({"no_code_at_head", "invalid_address"})
_YOUNG_WALLET_REENRICH_SECS = 7 * 24 * 3600
# Within the young-miss window, do not re-burn Transfer scans on every trade.
_YOUNG_MISS_RESCAN_COOLDOWN_SECS = 30 * 60
# After the young window, a miss is rescanned once a day so a later deposit is collected.
_MATURE_MISS_RESCAN_SECS = 24 * 3600


def funding_dim_blocks_reuse(row: ProxyFundingModel, *, can_upgrade: bool) -> bool:
    """When True, inner lookup and sibling reuse must not short-circuit."""
    if not can_upgrade:
        return False
    if _protocol_funder_needs_rescan(row.payload, can_upgrade=True):
        return True
    if _funding_miss_needs_rescan(row):
        return True
    if _creation_needs_rescan(row):
        return True
    return row.funding_lookup_status == "partial" and funding_payload_scan_incomplete(row.payload)


def _creation_needs_rescan(row: ProxyFundingModel) -> bool:
    """A null creation time is unfinished unless the search settled on no code."""
    if row.wallet_created_at is not None:
        return False
    mapping = json_object(row.payload)
    reason = None if mapping is None else mapping.get("creation_reason")
    return reason not in _SETTLED_WITHOUT_CREATION


async def _defer_creation_rescan(context: ArmContext, row: ProxyFundingModel) -> bool:
    """Skip a creation-only funding redo while live insert_time work is already deep.

    Reuse stays blocked for null-creation rows, so the search returns on a later
    attempt. Truncated / young-miss / protocol upgrades are not deferred.
    """
    if not _creation_only_upgrade(row):
        return False
    return await _insert_time_backlog_deep(context)


def _creation_only_upgrade(row: ProxyFundingModel) -> bool:
    if not _creation_needs_rescan(row):
        return False
    if _funding_miss_needs_rescan(row):
        return False
    if row.funding_lookup_status == "partial" and funding_payload_scan_incomplete(row.payload):
        return False
    return not _protocol_funder_needs_rescan(row.payload, can_upgrade=True)


async def _insert_time_backlog_deep(context: ArmContext) -> bool:
    from polymarket_insider_tracker.ingestor.archive.enrichment import (
        INSERT_TIME_BACKLOG_PRESSURE,
    )
    from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

    pending = await FeaturingEnrichmentRepository(context.session).count_pending_insert_time()
    return pending >= INSERT_TIME_BACKLOG_PRESSURE


def _funding_miss_needs_rescan(row: ProxyFundingModel) -> bool:
    """Rescan a miss on a cooldown so a later deposit is not frozen in.

    Young wallets use a 30-minute cooldown. Older misses wait a day so repeat
    trades do not each repeat the Transfer walk.
    """
    created_at = row.wallet_created_at
    if row.funding_lookup_status != "miss" or created_at is None:
        return False
    return _miss_cooldown_elapsed(created_at, row.known_at, now=datetime.now(UTC))


def _miss_cooldown_elapsed(created_at: datetime, known_at: datetime, *, now: datetime) -> bool:
    elapsed = (now - _as_utc(known_at)).total_seconds()
    if _wallet_in_young_miss_window(created_at, now=now):
        return elapsed >= _YOUNG_MISS_RESCAN_COOLDOWN_SECS
    return elapsed >= _MATURE_MISS_RESCAN_SECS


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _wallet_in_young_miss_window(created_at: datetime, *, now: datetime) -> bool:
    age = (now - _as_utc(created_at)).total_seconds()
    return 0 <= age < _YOUNG_WALLET_REENRICH_SECS


def _reusable_funding(row: ProxyFundingModel, *, can_upgrade: bool) -> bool:
    """Reuse completed non-stub rows; stub pending is not reused when a runner is available."""
    if is_stub_funding_payload(row.payload):
        return not can_upgrade and row.funding_lookup_status == "pending"
    dune_reuse = _dune_reuse_without_runner(row, can_upgrade=can_upgrade)
    if dune_reuse is not None:
        return dune_reuse
    if not funding_payload_current(row.payload):
        return False
    if funding_dim_blocks_reuse(row, can_upgrade=can_upgrade):
        return False
    return row.funding_lookup_status in _SUCCESS


def _dune_reuse_without_runner(row: ProxyFundingModel, *, can_upgrade: bool) -> bool | None:
    if can_upgrade or not _dune_identity_row(row.payload):
        return None
    return row.funding_lookup_status in _SUCCESS or row.funding_lookup_status == "pending"


def _protocol_funder_needs_rescan(payload: object | None, *, can_upgrade: bool) -> bool:
    """Refuse reuse of protocol-funder payloads when a transfer scanner is available."""
    if not can_upgrade:
        return False
    from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
        funding_payload_has_protocol_funder,
    )

    return funding_payload_has_protocol_funder(payload)


async def _covering_funding(
    context: ArmContext, latest: ProxyFundingModel | None
) -> ProxyFundingModel | None:
    from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
        funding_as_of_trade,
    )

    if latest is None:
        return None
    return await funding_as_of_trade(context.session, context.trade)


async def _latest_funding(context: ArmContext) -> ProxyFundingModel | None:
    result = await context.session.execute(
        select(ProxyFundingModel)
        .where(ProxyFundingModel.proxy_wallet == context.trade.proxy_wallet)
        .order_by(ProxyFundingModel.known_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
