"""Retire pending enrichment jobs that no longer qualify."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import HYDRATE_UPGRADE_TRIGGER
from polymarket_insider_tracker.ingestor.archive.featuring import (
    SessionFactory,
    should_run_featuring_workers,
    stored_featuring_cutoff_usdc,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    FULLY_ENRICHED,
    closest_covering_wallet,
    wallet_covers_trade,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_upgrades import (
    RESUME_KEY,
    upgrade_fits_heavy_cap,
    upgrade_spent,
    without_resume,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import hydrate_payload_truncated
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    EnrichmentWorkItemModel,
    TradeFeaturesModel,
    TradeModel,
)
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

__all__ = ["retire_unqualified_enrichment"]

_Job = tuple[EnrichmentWorkItemModel, TradeModel]


async def retire_unqualified_enrichment(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    now: datetime | None = None,
) -> int:
    """Abandon pending regime upgrades below cutoff and unneeded hydrate upgrades."""
    if not should_run_featuring_workers(archive):
        return 0
    stamp = now if now is not None else datetime.now(UTC)
    async with db_manager.get_async_session() as session:
        retired = await _retire_regime_upgrades(session, archive, stamp)
        retired += await _retire_hydrate_upgrades(session, archive, stamp)
        await session.commit()
    return retired


async def _pending_jobs(session: AsyncSession, trigger: str) -> list[_Job]:
    result = await session.execute(
        select(EnrichmentWorkItemModel, TradeModel)
        .join(
            TradeModel,
            and_(
                TradeModel.observation_id == EnrichmentWorkItemModel.observation_id,
                TradeModel.trade_ts == EnrichmentWorkItemModel.trade_ts,
            ),
        )
        .where(EnrichmentWorkItemModel.status == "pending")
        .where(EnrichmentWorkItemModel.trigger == trigger)
        .order_by(EnrichmentWorkItemModel.trade_ts.asc(), EnrichmentWorkItemModel.work_id.asc())
    )
    return [(work, trade) for work, trade in result.all()]


async def _retire(session: AsyncSession, work_ids: list[int], reason: str, now: datetime) -> int:
    if not work_ids:
        return 0
    result = await session.execute(
        update(EnrichmentWorkItemModel)
        .where(EnrichmentWorkItemModel.work_id.in_(work_ids))
        .where(EnrichmentWorkItemModel.status == "pending")
        .values(status="abandoned", finished_at=now, last_error=reason)
        .returning(EnrichmentWorkItemModel.work_id)
        .execution_options(synchronize_session=False)
    )
    return len(result.all())


async def _retire_regime_upgrades(
    session: AsyncSession, archive: ArchiveSettings, now: datetime
) -> int:
    below = [
        int(work.work_id)
        for work, trade in await _pending_jobs(session, "regime_upgrade")
        if Decimal(str(trade.notional_usdc))
        < stored_featuring_cutoff_usdc(archive, trade.featuring_config_version)
    ]
    return await _retire(session, below, "retired_below_notional", now)


async def _retire_hydrate_upgrades(
    session: AsyncSession, archive: ArchiveSettings, now: datetime
) -> int:
    by_wallet: dict[str, list[_Job]] = defaultdict(list)
    for job in await _pending_jobs(session, HYDRATE_UPGRADE_TRIGGER):
        by_wallet[str(job[1].proxy_wallet)].append(job)
    if not by_wallet:
        return 0
    attempted = await _attempted_upgrades(session)
    retired = 0
    for wallet, jobs in by_wallet.items():
        retired += await _retire_wallet_upgrades(session, archive, wallet, jobs, attempted, now)
    return retired


async def _retire_wallet_upgrades(
    session: AsyncSession,
    archive: ArchiveSettings,
    wallet: str,
    jobs: list[_Job],
    attempted: set[tuple[str, str]],
    now: datetime,
) -> int:
    rows = await _wallet_rows(session, wallet)
    keeper, duplicates = _split_keeper(jobs, rows)
    retired = await _retire(
        session, [int(work.work_id) for work, _ in duplicates], "retired_duplicate_upgrade", now
    )
    work, trade = keeper
    prior = _prior_for(rows, trade)
    reason = _upgrade_retirement_reason(prior, trade, archive) or _attempted_reason(
        (wallet, work.enrichment_budget_version) in attempted
    )
    if reason is None or not await _retire(session, [int(work.work_id)], reason, now):
        return retired
    await _after_upgrade_retired(session, trade, prior, archive, reason, now)
    return retired + 1


def _attempted_reason(attempted: bool) -> str | None:
    return "retired_upgrade_already_attempted" if attempted else None


async def _after_upgrade_retired(
    session: AsyncSession,
    trade: TradeModel,
    prior: ArchiveWalletModel | None,
    archive: ArchiveSettings,
    reason: str,
    now: datetime,
) -> None:
    if prior is not None and _has_resume(prior):
        prior.payload = without_resume(prior)
    if reason == "retired_upgrade_already_hit":
        await _refresh_if_stale(session, trade, archive, now)


async def _attempted_upgrades(session: AsyncSession) -> set[tuple[str, str]]:
    result = await session.execute(
        select(TradeModel.proxy_wallet, EnrichmentWorkItemModel.enrichment_budget_version)
        .join(
            TradeModel,
            and_(
                TradeModel.observation_id == EnrichmentWorkItemModel.observation_id,
                TradeModel.trade_ts == EnrichmentWorkItemModel.trade_ts,
            ),
        )
        .where(EnrichmentWorkItemModel.trigger == HYDRATE_UPGRADE_TRIGGER)
        .where(EnrichmentWorkItemModel.status.in_(("running", "completed")))
        .distinct()
    )
    return {(str(wallet), str(version)) for wallet, version in result.all()}


async def _refresh_if_stale(
    session: AsyncSession, trade: TradeModel, archive: ArchiveSettings, now: datetime
) -> None:
    if trade.wallet_hydrate_status != "partial":
        return
    snapshot = await session.get(
        TradeFeaturesModel,
        (trade.observation_id, trade.trade_ts, archive.feature_version, FULLY_ENRICHED),
    )
    if snapshot is None:
        return
    await FeaturingEnrichmentRepository(session).enqueue_rematerialize(
        observation_id=trade.observation_id,
        trade_ts=trade.trade_ts,
        enrichment_budget_version=archive.enrichment_budget_version,
        enqueued_at=now,
    )


async def _wallet_rows(session: AsyncSession, wallet: str) -> list[ArchiveWalletModel]:
    result = await session.execute(
        select(ArchiveWalletModel)
        .where(ArchiveWalletModel.proxy_wallet == wallet)
        .order_by(ArchiveWalletModel.known_at.desc())
    )
    return list(result.scalars().all())


def _has_resume(row: ArchiveWalletModel) -> bool:
    return RESUME_KEY in (json_object(row.payload) or {})


def _prior_for(rows: list[ArchiveWalletModel], trade: TradeModel) -> ArchiveWalletModel | None:
    covering = closest_covering_wallet(rows, trade)
    if covering is not None:
        return covering
    return rows[0] if rows else None


def _split_keeper(jobs: list[_Job], rows: list[ArchiveWalletModel]) -> tuple[_Job, list[_Job]]:
    """Keep the job that can resume, else the earliest fill."""
    resumable = [job for job in jobs if _resumes_from(rows, job[1])]
    keeper = (resumable or jobs)[0]
    return keeper, [job for job in jobs if job is not keeper]


def _resumes_from(rows: list[ArchiveWalletModel], trade: TradeModel) -> bool:
    prior = _prior_for(rows, trade)
    return prior is not None and _has_resume(prior) and prior.event_horizon_at == trade.trade_ts


def _upgrade_retirement_reason(
    prior: ArchiveWalletModel | None, trade: TradeModel, archive: ArchiveSettings
) -> str | None:
    if prior is None:
        return None
    if prior.wallet_hydrate_status == "hit":
        return "retired_upgrade_already_hit" if wallet_covers_trade(prior, trade) else None
    return _partial_retirement_reason(prior.payload, archive)


def _partial_retirement_reason(payload: object | None, archive: ArchiveSettings) -> str | None:
    if not hydrate_payload_truncated(payload):
        return None
    if upgrade_spent(payload, archive):
        return "retired_upgrade_already_attempted"
    if not upgrade_fits_heavy_cap(payload, archive):
        return "retired_upgrade_exceeds_cap"
    return None
