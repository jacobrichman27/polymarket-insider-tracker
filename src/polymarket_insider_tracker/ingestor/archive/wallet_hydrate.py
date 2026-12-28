"""Lifetime hydrate arm and versioned wallets writes."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.enrichment import (
    HYDRATE_UPGRADE_TRIGGER,
    ArmContext,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_upgrades import (
    RESUME_KEY,
    UPGRADE_ATTEMPT_KEY,
    enqueue_wallet_upgrade,
    refresh_wallet_fills,
    upgrade_fits_heavy_cap,
    upgrade_spent,
    without_resume,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
    HydrateResumeState,
    HydrateWalkResult,
    decode_resume_state,
    encode_resume_state,
    walk_lifetime_hydrate,
)
from polymarket_insider_tracker.storage.models import ArchiveWalletModel, TradeModel

__all__ = [
    "HydrateWalkRunner",
    "apply_heavy_ledger_caps",
    "heavy_pages_configured",
    "hydrate_dim_blocks_reuse",
    "hydrate_payload_current",
    "hydrate_payload_truncated",
    "is_stub_hydrate_payload",
    "lifetime_is_first_trade_value",
    "require_hydrate_status",
    "run_hydrate_arm",
]

_STUB_SOURCE = "data_api_stub"
_HIT_STATUSES = frozenset({"hit", "partial", "miss", "failed"})
_COMPLETED_HYDRATE_STATUSES = frozenset({"hit", "partial", "miss", "failed", "ok"})
_CURRENT_PAYLOAD_KEYS = frozenset(
    {
        "trade_count",
        "market_count",
        "first_trade_ts",
        "last_trade_ts",
        "lifetime_volume_usdc",
        "resolved_bets",
        "realized_pnl_sum",
        "cost_basis_sum",
        "closed_sort",
    }
)

HydrateWalkRunner = Callable[[ArmContext], Awaitable[HydrateWalkResult]]


def lifetime_is_first_trade_value(*, complete: bool, empty_walk: bool) -> bool | None:
    """True on complete empty walk, False on complete non-empty walk, else null."""
    if not complete:
        return None
    return empty_walk


def require_hydrate_status(status: str | None) -> str:
    """Analysis must stratify by wallet_hydrate_status; reject silent hybrids."""
    if status is None or status == "":
        raise ValueError("wallet_hydrate_status required for hydrate/archive hybrid analysis")
    return status


def is_stub_hydrate_payload(payload: object | None) -> bool:
    mapping = json_object(payload)
    return mapping is not None and mapping.get("source") == _STUB_SOURCE


def hydrate_payload_current(payload: object | None) -> bool:
    """True when a non-stub hydrate payload includes the current lifetime keys."""
    mapping = json_object(payload)
    if is_stub_hydrate_payload(payload) or mapping is None:
        return False
    return _CURRENT_PAYLOAD_KEYS.issubset(mapping)


def _hit_missing_first_trade_clock(row: ArchiveWalletModel) -> bool:
    """Complete empty history still needs this trade's timestamp as the first clock."""
    if row.wallet_hydrate_status != "hit" or row.lifetime_is_first_trade is not True:
        return False
    mapping = json_object(row.payload)
    return mapping is None or mapping.get("first_trade_ts") is None


def hydrate_payload_truncated(payload: object | None) -> bool:
    """True when a hydrate walk stopped early for page budget."""
    mapping = json_object(payload)
    return mapping is not None and mapping.get("truncated") is True


def hydrate_dim_blocks_reuse(
    row: ArchiveWalletModel, *, can_upgrade: bool, upgrade: bool = False
) -> bool:
    """When True, inner walk and sibling reuse must not short-circuit.

    Truncated partials are reused by later fills; only the upgrade trigger walks again.
    """
    if not can_upgrade:
        return False
    if row.wallet_hydrate_status == "hit" and row.lifetime_is_first_trade is None:
        return True
    if _hit_missing_first_trade_clock(row):
        return True
    return upgrade and _truncated_partial(row)


def _truncated_partial(row: ArchiveWalletModel) -> bool:
    return row.wallet_hydrate_status == "partial" and hydrate_payload_truncated(row.payload)


async def run_hydrate_arm(context: ArmContext) -> str:
    from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
        wallet_as_of_trade,
    )

    existing = await wallet_as_of_trade(context.session, context.trade)
    prior = await _heavy_budget_prior(context, existing)
    allow_heavy = _allow_heavy_hydrate(context)
    heavy = allow_heavy and _resolve_heavy_hydrate(context, prior)
    apply_heavy_ledger_caps(context, heavy=heavy)
    # Start hydrate seconds here so funding/creation wall-clock does not consume them.
    context.ledger.mark_hydrate_clock_start()
    skipped = _hydrate_budget_skip(context)
    if skipped is not None:
        return skipped
    can_upgrade = context.fetch_hydrate is not None or context.fetch_hydrate_json is not None
    if existing is not None and _reusable_hydrate_status(
        existing, can_upgrade=can_upgrade, upgrade=heavy
    ):
        return existing.wallet_hydrate_status
    return await _walk_or_upgrade(context, prior if heavy else None, allow_heavy=allow_heavy)


async def _walk_or_upgrade(
    context: ArmContext, upgrade_from: ArchiveWalletModel | None, *, allow_heavy: bool
) -> str:
    if upgrade_from is not None:
        return await _upgrade_and_persist(context, upgrade_from)
    return await _walk_and_persist(context, allow_heavy=allow_heavy)


def _hydrate_budget_skip(context: ArmContext) -> str | None:
    if not context.ledger.can_spend_hydrate_page():
        return "skipped_budget"
    if context.ledger.hydrate_time_exhausted():
        return "skipped_budget"
    return None


async def _walk_and_persist(context: ArmContext, *, allow_heavy: bool) -> str:
    used = context.ledger.hydrate_pages_used
    standard_cap = context.archive.enrichment_hydrate_pages
    heavy_cap = context.archive.enrichment_hydrate_pages_heavy
    walk = await _run_walk(
        context,
        page_budget=max(0, standard_cap - used),
        page_budget_heavy=_heavy_remaining(heavy_cap, standard_cap, used, allow_heavy=allow_heavy),
    )
    payload = dict(walk.payload)
    if await _enqueue_hydrate_upgrade_if_truncated(context, payload) and walk.resume is not None:
        payload[RESUME_KEY] = encode_resume_state(walk.resume)
    await _persist_walk(context, walk, payload)
    return walk.status


async def _persist_walk(
    context: ArmContext, walk: HydrateWalkResult, payload: dict[str, Any]
) -> None:
    context.ledger.hydrate_pages_used += max(1, walk.pages_used)
    context.session.add(
        ArchiveWalletModel(
            proxy_wallet=context.trade.proxy_wallet,
            known_at=datetime.now(UTC),
            wallet_hydrate_status=walk.status,
            lifetime_is_first_trade=walk.lifetime_is_first_trade,
            payload=payload,
            event_horizon_at=_persisted_hydrate_horizon(walk.status, context.trade.trade_ts),
        )
    )
    await context.session.flush()


async def _upgrade_and_persist(context: ArmContext, prior: ArchiveWalletModel) -> str:
    """Continue a truncated walk once; keep the earlier partial if that fails."""
    archive = context.archive
    if upgrade_spent(prior.payload, archive) or not upgrade_fits_heavy_cap(prior.payload, archive):
        return await _keep_prior(context, prior)
    resume = _matching_resume(context, prior)
    prior.payload = without_resume(prior)
    walk = await _upgrade_walk(context, prior, resume)
    if walk.status not in ("hit", "partial"):
        context.ledger.hydrate_pages_used += max(1, walk.pages_used)
        return await _keep_prior(context, prior)
    payload = dict(walk.payload)
    if walk.status == "partial":
        payload[UPGRADE_ATTEMPT_KEY] = archive.enrichment_budget_version
    await _persist_walk(context, walk, payload)
    if walk.status == "hit":
        await refresh_wallet_fills(context.session, context.trade, archive)
    return walk.status


async def _keep_prior(context: ArmContext, prior: ArchiveWalletModel) -> str:
    from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
        wallet_covers_trade,
    )

    payload: dict[str, Any] = without_resume(prior)
    payload[UPGRADE_ATTEMPT_KEY] = context.archive.enrichment_budget_version
    prior.payload = payload
    await context.session.flush()
    if wallet_covers_trade(prior, context.trade):
        return prior.wallet_hydrate_status
    # No covering row exists for this fill, so record the standard walk for it.
    return await _walk_and_persist(context, allow_heavy=False)


def _matching_resume(context: ArmContext, prior: ArchiveWalletModel) -> HydrateResumeState | None:
    mapping = json_object(prior.payload) or {}
    state = decode_resume_state(mapping.get(RESUME_KEY))
    if state is None or state.end_epoch != int(context.trade.trade_ts.timestamp()):
        return None
    return state


async def _upgrade_walk(
    context: ArmContext, prior: ArchiveWalletModel, resume: HydrateResumeState | None
) -> HydrateWalkResult:
    remaining = max(
        0, context.archive.enrichment_hydrate_pages_heavy - context.ledger.hydrate_pages_used
    )
    stats = json_object((json_object(prior.payload) or {}).get("user_stats"))
    if resume is None or stats is None or resume.pages_used >= remaining:
        return await _run_walk(context, page_budget=remaining)
    walk = await _run_walk(
        context,
        page_budget=remaining - resume.pages_used,
        resume=resume,
        resume_stats=dict(stats),
    )
    if walk.status != "failed" or _walk_expired(context):
        return walk
    # A stale cursor cannot continue; start over within the same cap.
    return await _run_walk(context, page_budget=remaining)


def _walk_expired(context: ArmContext) -> bool:
    return context.ledger.hydrate_time_exhausted() or context.ledger.wall_exhausted()


def _persisted_hydrate_horizon(status: str, trade_ts: datetime) -> datetime | None:
    """Completed walks store the walked fill; pending and budget skips stay uncovered."""
    if status in _COMPLETED_HYDRATE_STATUSES:
        return trade_ts
    return None


async def _heavy_budget_prior(
    context: ArmContext, existing: ArchiveWalletModel | None
) -> ArchiveWalletModel | None:
    """Use the covering dim for heavy pages, else the latest stored wallet row."""
    if existing is not None:
        return existing
    return await _latest_wallet_row(context.session, context.trade)


async def _latest_wallet_row(session: AsyncSession, trade: TradeModel) -> ArchiveWalletModel | None:
    """Latest wallet dim for budget, including stored rows that do not cover."""
    result = await session.execute(
        select(ArchiveWalletModel)
        .where(ArchiveWalletModel.proxy_wallet == str(trade.proxy_wallet))
        .order_by(ArchiveWalletModel.known_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _allow_heavy_hydrate(context: ArmContext) -> bool:
    """Heavy walks run only on the dedicated upgrade trigger (keeps insert_time short)."""
    return context.work_trigger == HYDRATE_UPGRADE_TRIGGER


def _resolve_heavy_hydrate(context: ArmContext, existing: ArchiveWalletModel | None) -> bool:
    """Selective heavy when configured and the prior walk stopped early."""
    if not heavy_pages_configured(context):
        return False
    return existing is not None and hydrate_payload_truncated(existing.payload)


def heavy_pages_configured(context: ArmContext) -> bool:
    return context.archive.enrichment_hydrate_pages_heavy > context.archive.enrichment_hydrate_pages


def apply_heavy_ledger_caps(context: ArmContext, *, heavy: bool) -> None:
    """Raise ledger hydrate page/time caps for a selective heavy attempt."""
    if not heavy:
        return
    pages = context.archive.enrichment_hydrate_pages_heavy
    seconds = context.archive.enrichment_hydrate_seconds_heavy
    if pages > context.ledger.hydrate_pages:
        context.ledger.hydrate_pages = pages
    if seconds > context.ledger.hydrate_seconds:
        context.ledger.hydrate_seconds = seconds


async def _run_walk(
    context: ArmContext,
    *,
    page_budget: int,
    page_budget_heavy: int | None = None,
    resume: HydrateResumeState | None = None,
    resume_stats: dict[str, Any] | None = None,
) -> HydrateWalkResult:
    runner = context.fetch_hydrate
    if runner is not None:
        return await runner(context)
    fetcher = context.fetch_hydrate_json
    if fetcher is None:
        return _stub_pending()
    return await walk_lifetime_hydrate(
        proxy_wallet=str(context.trade.proxy_wallet),
        trade_ts=context.trade.trade_ts,
        page_budget=page_budget,
        page_budget_heavy=page_budget_heavy,
        fetch_json=fetcher,
        expired=lambda: _walk_expired(context),
        resume=resume,
        resume_stats=resume_stats,
    )


def _heavy_remaining(
    heavy_cap: int, standard_cap: int, used: int, *, allow_heavy: bool
) -> int | None:
    if not allow_heavy or heavy_cap <= standard_cap:
        return None
    return max(0, heavy_cap - used)


async def _enqueue_hydrate_upgrade_if_truncated(context: ArmContext, payload: object) -> bool:
    """Queue one lower-priority heavy walk for this wallet when it stopped early."""
    if context.work_trigger == HYDRATE_UPGRADE_TRIGGER:
        return False
    if not heavy_pages_configured(context) or not hydrate_payload_truncated(payload):
        return False
    return await enqueue_wallet_upgrade(context.session, context.trade, context.archive, payload)


def _stub_pending() -> HydrateWalkResult:
    return HydrateWalkResult(
        status="pending",
        lifetime_is_first_trade=None,
        payload={"source": _STUB_SOURCE},
        event_horizon_at=None,
        pages_used=1,
    )


def _reusable_hydrate_status(
    existing: ArchiveWalletModel, *, can_upgrade: bool, upgrade: bool = False
) -> bool:
    """Reuse completed non-stub rows; upgrade stub pending or hit rows missing first-trade flag."""
    if is_stub_hydrate_payload(existing.payload):
        return not can_upgrade and existing.wallet_hydrate_status == "pending"
    if not hydrate_payload_current(existing.payload):
        return False
    if hydrate_dim_blocks_reuse(existing, can_upgrade=can_upgrade, upgrade=upgrade):
        return False
    return existing.wallet_hydrate_status in _HIT_STATUSES or existing.wallet_hydrate_status == "ok"
