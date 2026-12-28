"""Once-per-wallet lifetime hydrate upgrades."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import HYDRATE_UPGRADE_TRIGGER
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import estimated_walk_pages
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    EnrichmentWorkItemModel,
    TradeFeaturesModel,
    TradeModel,
)
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

__all__ = [
    "RESUME_KEY",
    "UPGRADE_ATTEMPT_KEY",
    "enqueue_wallet_upgrade",
    "refresh_wallet_fills",
    "upgrade_fits_heavy_cap",
    "upgrade_spent",
    "without_resume",
]

RESUME_KEY = "hydrate_resume"
UPGRADE_ATTEMPT_KEY = "hydrate_upgrade_budget"
_ACTIVE = ("pending", "running")


def upgrade_fits_heavy_cap(payload: object | None, archive: ArchiveSettings) -> bool:
    heavy = archive.enrichment_hydrate_pages_heavy
    mapping = json_object(payload)
    if mapping is None or heavy <= archive.enrichment_hydrate_pages:
        return False
    return estimated_walk_pages(mapping) <= heavy


def upgrade_spent(payload: object | None, archive: ArchiveSettings) -> bool:
    mapping = json_object(payload)
    return mapping is not None and mapping.get(UPGRADE_ATTEMPT_KEY) == (
        archive.enrichment_budget_version
    )


def _work_trade_join() -> Any:
    return and_(
        TradeModel.observation_id == EnrichmentWorkItemModel.observation_id,
        TradeModel.trade_ts == EnrichmentWorkItemModel.trade_ts,
    )


async def _wallet_has_upgrade(
    session: AsyncSession, proxy_wallet: str, budget_version: str
) -> bool:
    result = await session.execute(
        select(EnrichmentWorkItemModel.work_id)
        .join(TradeModel, _work_trade_join())
        .where(TradeModel.proxy_wallet == proxy_wallet)
        .where(EnrichmentWorkItemModel.trigger == HYDRATE_UPGRADE_TRIGGER)
        .where(EnrichmentWorkItemModel.enrichment_budget_version == budget_version)
        .where(EnrichmentWorkItemModel.status != "abandoned")
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def enqueue_wallet_upgrade(
    session: AsyncSession, trade: TradeModel, archive: ArchiveSettings, payload: object
) -> bool:
    """Queue the single upgrade for this wallet when the full walk can fit."""
    if not upgrade_fits_heavy_cap(payload, archive):
        return False
    version = archive.enrichment_budget_version
    if await _wallet_has_upgrade(session, str(trade.proxy_wallet), version):
        return False
    queued = await FeaturingEnrichmentRepository(session).enqueue_work(
        observation_id=trade.observation_id,
        trade_ts=trade.trade_ts,
        enrichment_budget_version=version,
        trigger=HYDRATE_UPGRADE_TRIGGER,
        enqueued_at=datetime.now(UTC),
    )
    return queued is not None


def _has_active_work() -> Any:
    return exists(
        select(EnrichmentWorkItemModel.work_id)
        .where(EnrichmentWorkItemModel.observation_id == TradeModel.observation_id)
        .where(EnrichmentWorkItemModel.trade_ts == TradeModel.trade_ts)
        .where(EnrichmentWorkItemModel.status.in_(_ACTIVE))
    )


async def refresh_wallet_fills(
    session: AsyncSession, trade: TradeModel, archive: ArchiveSettings
) -> int:
    """Re-materialize later partial fills of this wallet after a successful upgrade."""
    from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
        FULLY_ENRICHED,
    )

    result = await session.execute(
        select(TradeModel.observation_id, TradeModel.trade_ts)
        .join(
            TradeFeaturesModel,
            and_(
                TradeFeaturesModel.observation_id == TradeModel.observation_id,
                TradeFeaturesModel.trade_ts == TradeModel.trade_ts,
            ),
        )
        .where(TradeModel.proxy_wallet == trade.proxy_wallet)
        .where(TradeModel.trade_ts >= trade.trade_ts)
        .where(TradeModel.observation_id != trade.observation_id)
        .where(TradeModel.wallet_hydrate_status == "partial")
        .where(TradeFeaturesModel.feature_version == archive.feature_version)
        .where(TradeFeaturesModel.order_as_of_contract == FULLY_ENRICHED)
        .where(~_has_active_work())
    )
    repo = FeaturingEnrichmentRepository(session)
    now = datetime.now(UTC)
    queued = 0
    for observation_id, trade_ts in result.all():
        item = await repo.enqueue_rematerialize(
            observation_id=str(observation_id),
            trade_ts=trade_ts,
            enrichment_budget_version=archive.enrichment_budget_version,
            enqueued_at=now,
        )
        if item is None:
            item = await _reopen_finished_retry(
                session, str(observation_id), trade_ts, archive.enrichment_budget_version, now
            )
        queued += int(item is not None)
    return queued


async def _reopen_finished_retry(
    session: AsyncSession,
    observation_id: str,
    trade_ts: datetime,
    budget_version: str,
    now: datetime,
) -> EnrichmentWorkItemModel | None:
    result = await session.execute(
        select(EnrichmentWorkItemModel)
        .where(EnrichmentWorkItemModel.observation_id == observation_id)
        .where(EnrichmentWorkItemModel.trade_ts == trade_ts)
        .where(EnrichmentWorkItemModel.enrichment_budget_version == budget_version)
        .where(EnrichmentWorkItemModel.trigger == "retry")
    )
    item = result.scalar_one_or_none()
    if item is None or item.status in _ACTIVE:
        return None
    item.status = "pending"
    item.enqueued_at = now
    item.started_at = None
    item.finished_at = None
    item.last_error = None
    await session.flush()
    return item


def without_resume(row: ArchiveWalletModel) -> dict[str, object]:
    mapping = json_object(row.payload) or {}
    mapping.pop(RESUME_KEY, None)
    return mapping
