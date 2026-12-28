"""Durable featuring catch-up keeps as-of stamps and enqueues missed hot upgrades."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.constants import ORDER_AS_OF_LIVE
from polymarket_insider_tracker.ingestor.archive.featuring import (
    catch_up_featuring_gaps,
    enqueue_after_insert,
    enqueue_hot_backfill_for_market,
)
from polymarket_insider_tracker.ingestor.archive.workers import warm_market_metadata
from polymarket_insider_tracker.ingestor.trade_rows import TradeObservation, parse_trade_row
from polymarket_insider_tracker.storage.models import (
    EnrichmentWorkItemModel,
    TradeFeaturesModel,
    TradeModel,
)
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository
from tests.fakes.trades import trade_row as provider_row
from tests.ingestor.featured_enrichment_harness import market_row, memory_factory
from tests.ingestor.featured_enrichment_harness import trade_row as tape_row


def _archive() -> ArchiveSettings:
    return ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)


def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _observation(*, size: str, when: datetime) -> TradeObservation:
    ts = int(when.timestamp())
    parsed = parse_trade_row(
        provider_row(timestamp=ts, size=size, price="0.55", market="cond-1", transaction=9),
        now=ts,
    )
    assert isinstance(parsed, TradeObservation)
    return parsed


@pytest.mark.asyncio
async def test_insert_unknown_enqueues_upgrade_when_latest_market_is_private_edge() -> None:
    engine, factory, db = await memory_factory()
    now = _now()
    obs = _observation(size="10000", when=now)
    ts = obs.event.timestamp
    async with factory() as session:
        session.add(
            market_row(condition_id=obs.event.market_id, known_at=ts + timedelta(seconds=1))
        )
        session.add(
            tape_row(
                observation_id=obs.identity,
                trade_ts=ts,
                condition_id=obs.event.market_id,
                wallet=obs.event.wallet_address,
                tx=obs.event.trade_id,
                size="10000",
            )
        )
        await session.commit()
    decision = await enqueue_after_insert(db, observation=obs, archive=_archive())
    assert decision is not None
    assert decision.reason == "regime_unknown"
    async with factory() as session:
        trade = await session.get(TradeModel, {"trade_ts": ts, "observation_id": obs.identity})
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
    assert trade is not None
    assert trade.featuring_reason == "regime_unknown"
    assert [row.trigger for row in work] == ["regime_upgrade"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_warm_existing_market_still_enqueues_missed_upgrade() -> None:
    engine, factory, db = await memory_factory()
    now = _now()
    fetches = 0

    async def fetch(_condition_id: str) -> dict[str, object]:
        nonlocal fetches
        fetches += 1
        return {}

    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=now + timedelta(seconds=1)))
        row = tape_row(observation_id="obs-late", trade_ts=now, size="10000")
        row.featuring_reason = "regime_unknown"
        row.notional_usdc = Decimal("5500")
        session.add(row)
        await session.commit()
    archive = _archive()
    assert await warm_market_metadata(
        db, condition_id="cond-1", archive=archive, fetch_market=fetch
    )
    assert fetches == 0
    await _await_tracked()
    async with factory() as session:
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
        trade = await session.get(TradeModel, {"trade_ts": now, "observation_id": "obs-late"})
    assert trade is not None
    assert trade.featuring_reason == "regime_unknown"
    assert [item.trigger for item in work] == ["regime_upgrade"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_completed_and_abandoned_work_are_not_reenqueued() -> None:
    engine, factory, _db = await memory_factory()
    now = _now()
    archive = _archive()
    async with factory() as session:
        done = tape_row(observation_id="obs-done", trade_ts=now, size="10000")
        done.featuring_reason = "regime_unknown"
        abandoned = tape_row(observation_id="obs-aban", trade_ts=now, tx="0xdef", size="10000")
        abandoned.featuring_reason = "regime_unknown"
        session.add_all([done, abandoned])
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        first = await repo.enqueue_work(
            observation_id="obs-done",
            trade_ts=now,
            enrichment_budget_version=archive.enrichment_budget_version,
            trigger="insert_time",
            enqueued_at=now,
        )
        second = await repo.enqueue_work(
            observation_id="obs-aban",
            trade_ts=now,
            enrichment_budget_version=archive.enrichment_budget_version,
            trigger="insert_time",
            enqueued_at=now,
        )
        assert first is not None and second is not None
        await repo.complete_work(first.work_id, finished_at=now)
        await repo.abandon_work(second.work_id, finished_at=now, last_error="trade_missing")
        count = await enqueue_hot_backfill_for_market(
            session,
            condition_id="cond-1",
            new_regime="private_edge_possible",
            archive=archive,
            now=now,
        )
        await session.commit()
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
    assert count == 0
    assert {row.trigger for row in work} == {"insert_time"}
    await engine.dispose()


@pytest.mark.asyncio
async def test_startup_catchup_stamps_null_featuring_and_enqueues_upgrade() -> None:
    engine, factory, db = await memory_factory()
    now = _now()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=now + timedelta(seconds=1)))
        row = tape_row(observation_id="obs-null", trade_ts=now, size="10000")
        row.featuring_reason = None
        session.add(row)
        await session.commit()
    await catch_up_featuring_gaps(db, archive=_archive(), now=now)
    async with factory() as session:
        trade = await session.get(TradeModel, {"trade_ts": now, "observation_id": "obs-null"})
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
    assert trade is not None
    assert trade.featuring_reason == "regime_unknown"
    assert [item.trigger for item in work] == ["regime_upgrade"]
    await engine.dispose()


async def _await_tracked() -> None:
    import asyncio

    from polymarket_insider_tracker.ingestor.archive.featuring import (
        drain_featuring_background_tasks,
    )

    await drain_featuring_background_tasks(timeout=1.0)
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_backfill_honors_stored_featuring_cutoff() -> None:
    engine, factory, _db = await memory_factory()
    now = _now()
    archive = _archive()
    async with factory() as session:
        row = tape_row(observation_id="obs-bv2", trade_ts=now, size="5000", price="0.50")
        row.featuring_reason = "regime_unknown"
        row.featuring_config_version = "b.v2"
        row.notional_usdc = Decimal("2500")
        session.add(row)
        await session.commit()
        count = await enqueue_hot_backfill_for_market(
            session,
            condition_id="cond-1",
            new_regime="private_edge_possible",
            archive=archive,
            now=now,
        )
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
    assert count == 0
    assert work == []
    await engine.dispose()


@pytest.mark.asyncio
async def test_backfill_skips_prior_budget_completion_and_existing_features() -> None:
    engine, factory, _db = await memory_factory()
    now = _now()
    async with factory() as session:
        done = tape_row(observation_id="obs-old", trade_ts=now, size="10000")
        done.featuring_reason = "eligible"
        featured = tape_row(observation_id="obs-feat", trade_ts=now, tx="0xfeat", size="10000")
        featured.featuring_reason = "regime_unknown"
        session.add_all([done, featured])
        session.add(
            TradeFeaturesModel(
                observation_id="obs-feat",
                trade_ts=now,
                feature_version="b.v26",
                order_as_of_contract=ORDER_AS_OF_LIVE,
                enrichment_budget_version="b.v1",
                fingerprint_version="b.v2",
                payload={"core": {}},
                materialized_at=now,
            )
        )
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        prior = await repo.enqueue_work(
            observation_id="obs-old",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        assert prior is not None
        await repo.complete_work(prior.work_id, finished_at=now)
        current = ArchiveSettings(
            ARCHIVE_ENABLED=True,
            ARCHIVE_FEATURING_ENABLED=True,
            ARCHIVE_ENRICHMENT_BUDGET_VERSION="b.v2",
        )
        count = await enqueue_hot_backfill_for_market(
            session,
            condition_id="cond-1",
            new_regime="private_edge_possible",
            archive=current,
            now=now,
        )
        work = list((await session.execute(select(EnrichmentWorkItemModel))).scalars().all())
    assert count == 0
    assert [row.observation_id for row in work] == ["obs-old"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_backfill_skips_work_still_pending_under_an_older_budget() -> None:
    engine, factory, _db = await memory_factory()
    now = _now()
    async with factory() as session:
        trade = tape_row(observation_id="obs-pending", trade_ts=now, size="10000")
        trade.featuring_reason = "regime_unknown"
        session.add(trade)
        await FeaturingEnrichmentRepository(session).enqueue_work(
            observation_id="obs-pending",
            trade_ts=now,
            enrichment_budget_version="b.v2",
            trigger="regime_upgrade",
            enqueued_at=now,
        )
        await session.commit()
        current = ArchiveSettings(
            ARCHIVE_ENABLED=True,
            ARCHIVE_FEATURING_ENABLED=True,
            ARCHIVE_ENRICHMENT_BUDGET_VERSION="b.v4",
        )
        count = await enqueue_hot_backfill_for_market(
            session,
            condition_id="cond-1",
            new_regime="private_edge_possible",
            archive=current,
            now=now,
        )
    await engine.dispose()
    assert count == 0
