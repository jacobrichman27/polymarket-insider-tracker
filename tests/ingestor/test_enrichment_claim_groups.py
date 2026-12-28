"""Fixed enrichment claim groups, the upgrade slot, and retirement of stale jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment_retirement import (
    retire_unqualified_enrichment,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_upgrades import (
    RESUME_KEY,
    UPGRADE_ATTEMPT_KEY,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    EnrichmentWorkItemModel,
    TradeFeaturesModel,
    TradeModel,
)
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

_NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)


async def _queue(
    session: AsyncSession,
    observation_id: str,
    trigger: str,
    *,
    at: datetime = _NOW,
    wallet: str | None = None,
    size: str = "10000",
) -> TradeModel:
    trade = trade_row(
        observation_id=observation_id,
        trade_ts=at,
        tx=observation_id,
        wallet=wallet or observation_id,
        size=size,
    )
    trade.featuring_reason = "eligible"
    session.add(trade)
    await session.flush()
    await FeaturingEnrichmentRepository(session).enqueue_work(
        observation_id=observation_id,
        trade_ts=at,
        enrichment_budget_version="b.v1",
        trigger=trigger,
        enqueued_at=at,
    )
    return trade


async def _claim(session: AsyncSession, now: datetime = _NOW) -> EnrichmentWorkItemModel:
    claimed = await FeaturingEnrichmentRepository(session).claim_next_pending(
        now=now, concurrency=8
    )
    assert claimed is not None
    return claimed


@pytest.mark.asyncio
async def test_groups_follow_one_fixed_order() -> None:
    engine, factory, _ = await memory_factory()
    expected = ["insert_time", "regime_upgrade", "retry", "classifier_control", "hydrate_upgrade"]
    async with factory() as session:
        for offset, trigger in enumerate(reversed(expected)):
            await _queue(session, trigger, trigger, at=_NOW - timedelta(seconds=30 - offset))
        claimed = [(await _claim(session)).trigger for _ in expected]
        assert claimed == expected
    await engine.dispose()


@pytest.mark.asyncio
async def test_only_one_hydrate_upgrade_runs() -> None:
    engine, factory, _ = await memory_factory()
    async with factory() as session:
        await _queue(session, "a", "hydrate_upgrade")
        await _queue(session, "b", "hydrate_upgrade")
        first = await _claim(session)
        repo = FeaturingEnrichmentRepository(session)
        assert await repo.claim_next_pending(now=_NOW) is None
        await repo.complete_work(first.work_id, finished_at=_NOW)
        assert (await _claim(session)).trigger == "hydrate_upgrade"
    await engine.dispose()


@pytest.mark.asyncio
async def test_overdue_share_rotates_across_lower_groups() -> None:
    engine, factory, _ = await memory_factory()
    old = _NOW - timedelta(hours=1)
    async with factory() as session:
        for index in range(3):
            await _queue(session, f"insert-{index}", "insert_time", at=old)
            await _queue(session, f"regime-{index}", "regime_upgrade", at=old)
            await _queue(session, f"control-{index}", "classifier_control", at=old)
        assert (await _claim(session)).trigger == "regime_upgrade"
        assert (await _claim(session)).trigger == "insert_time"
        later = _NOW + timedelta(seconds=121)
        assert (await _claim(session, later)).trigger == "classifier_control"
    await engine.dispose()


def _archive() -> ArchiveSettings:
    return ArchiveSettings(
        ARCHIVE_ENABLED=True,
        ARCHIVE_FEATURING_ENABLED=True,
        ARCHIVE_ENRICHMENT_HYDRATE_PAGES=50,
        ARCHIVE_ENRICHMENT_HYDRATE_PAGES_HEAVY=200,
    )


def _wallet(
    wallet: str,
    status: str = "partial",
    *,
    fills: int = 60_000,
    extra: dict[str, object] | None = None,
) -> ArchiveWalletModel:
    payload: dict[str, object] = {
        "user_stats": {"all_time_pnl": {"trade_count": fills}},
        "trade_count": 49_000,
        "market_count": 100,
        "resolved_bets": 0,
        "truncated": status == "partial",
    }
    payload.update(extra or {})
    return ArchiveWalletModel(
        proxy_wallet=wallet,
        known_at=stamp(),
        wallet_hydrate_status=status,
        lifetime_is_first_trade=False if status == "hit" else None,
        payload=payload,
        event_horizon_at=stamp(),
    )


@pytest.mark.asyncio
async def test_retirement_drops_unqualified_jobs() -> None:
    engine, factory, db = await memory_factory()
    archive = _archive()
    async with factory() as session:
        await _queue(session, "small", "regime_upgrade", at=stamp(), size="10")
        await _queue(session, "large", "regime_upgrade", at=stamp(), size="20000")
        await _queue(session, "dup-1", "hydrate_upgrade", at=stamp(), wallet="dup")
        await _queue(
            session, "dup-2", "hydrate_upgrade", at=stamp() + timedelta(seconds=1), wallet="dup"
        )
        await _queue(session, "huge", "hydrate_upgrade", at=stamp(), wallet="huge")
        await _queue(session, "spent", "hydrate_upgrade", at=stamp(), wallet="spent")
        done = await _queue(session, "done", "hydrate_upgrade", at=stamp(), wallet="done")
        done.wallet_hydrate_status = "partial"
        session.add(
            TradeFeaturesModel(
                observation_id="done",
                trade_ts=stamp(),
                feature_version=archive.feature_version,
                order_as_of_contract="fully_enriched",
                enrichment_budget_version=archive.enrichment_budget_version,
                fingerprint_version="fp",
                payload={},
                materialized_at=stamp(),
            )
        )
        session.add_all(
            [
                _wallet("dup", extra={RESUME_KEY: "state"}),
                _wallet("huge", fills=900_000, extra={RESUME_KEY: "state"}),
                _wallet("spent", extra={UPGRADE_ATTEMPT_KEY: archive.enrichment_budget_version}),
                _wallet("done", "hit"),
            ]
        )
        await session.commit()

    assert await retire_unqualified_enrichment(db, archive=archive, now=_NOW) == 5
    async with factory() as session:
        rows = (await session.execute(select(EnrichmentWorkItemModel))).scalars().all()
        reasons = {row.observation_id: row.last_error for row in rows if row.status == "abandoned"}
        pending = {(row.observation_id, row.trigger) for row in rows if row.status == "pending"}
        huge = await session.get(ArchiveWalletModel, ("huge", stamp()))
        assert huge is not None
        assert RESUME_KEY not in (json_object(huge.payload) or {})
    assert reasons == {
        "small": "retired_below_notional",
        "dup-2": "retired_duplicate_upgrade",
        "huge": "retired_upgrade_exceeds_cap",
        "spent": "retired_upgrade_already_attempted",
        "done": "retired_upgrade_already_hit",
    }
    assert pending == {
        ("large", "regime_upgrade"),
        ("dup-1", "hydrate_upgrade"),
        ("done", "retry"),
    }
    await engine.dispose()


@pytest.mark.asyncio
async def test_retirement_drops_upgrade_for_already_upgraded_wallet() -> None:
    engine, factory, db = await memory_factory()
    async with factory() as session:
        await _queue(session, "earlier", "hydrate_upgrade", at=stamp(), wallet="twice")
        await _queue(
            session, "later", "hydrate_upgrade", at=stamp() + timedelta(seconds=5), wallet="twice"
        )
        claimed = await _claim(session)
        await FeaturingEnrichmentRepository(session).complete_work(
            claimed.work_id, finished_at=_NOW
        )
        session.add(_wallet("twice"))
        await session.commit()
    assert await retire_unqualified_enrichment(db, archive=_archive(), now=_NOW) == 1
    async with factory() as session:
        later = (
            await session.execute(
                select(EnrichmentWorkItemModel).where(
                    EnrichmentWorkItemModel.observation_id == "later"
                )
            )
        ).scalar_one()
        assert later.last_error == "retired_upgrade_already_attempted"
    await engine.dispose()
