"""Eligible-first claims stay ahead until lower-rank work exceeds the starvation window."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from polymarket_insider_tracker.storage.models import Base, TradeModel
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository


def _trade(
    trade_ts: datetime,
    observation_id: str,
    *,
    featuring_reason: str,
) -> TradeModel:
    return TradeModel(
        trade_ts=trade_ts,
        observation_id=observation_id,
        observed_at=trade_ts,
        archive_start_at=trade_ts,
        source_id="src",
        transaction_hash=observation_id,
        proxy_wallet="0xabc",
        condition_id="c",
        token_id="t",
        outcome=None,
        outcome_index=None,
        side="BUY",
        price=Decimal("1"),
        size_shares=Decimal("1"),
        notional_usdc=Decimal("1"),
        source="test",
        neg_risk=None,
        outcome_repair_status="not_needed",
        outcome_repaired=None,
        outcome_index_repaired=None,
        receipt_status="not_attempted",
        info_knowability_regime=None,
        knowability_label_source=None,
        raw_row_json=None,
        featuring_reason=featuring_reason,
    )


async def _memory() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


@pytest.mark.asyncio
async def test_overdue_control_jumps_once_while_eligible_insert_is_pending() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    overdue = now - timedelta(seconds=121)
    async with factory() as session:
        later_overdue = overdue + timedelta(seconds=1)
        session.add(_trade(overdue, "obs-control", featuring_reason="classifier_control"))
        session.add(_trade(later_overdue, "obs-hydrate", featuring_reason="eligible"))
        session.add(_trade(now, "obs-elig", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-control",
            trade_ts=overdue,
            enrichment_budget_version="b.v1",
            trigger="classifier_control",
            enqueued_at=overdue,
        )
        await repo.enqueue_work(
            observation_id="obs-hydrate",
            trade_ts=later_overdue,
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=later_overdue,
        )
        await repo.enqueue_work(
            observation_id="obs-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        first = await repo.claim_next_pending(now=now)
        second = await repo.claim_next_pending(now=now)
        third = await repo.claim_next_pending(now=now)
    assert first is not None
    assert first.observation_id == "obs-control"
    assert second is not None
    assert second.observation_id == "obs-elig"
    assert third is not None
    assert third.observation_id == "obs-hydrate"
    await engine.dispose()


@pytest.mark.asyncio
async def test_eligible_insert_still_beats_recent_control() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    recent = now - timedelta(seconds=30)
    async with factory() as session:
        session.add(_trade(recent, "obs-control", featuring_reason="classifier_control"))
        session.add(_trade(now, "obs-elig", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-control",
            trade_ts=recent,
            enrichment_budget_version="b.v1",
            trigger="classifier_control",
            enqueued_at=recent,
        )
        await repo.enqueue_work(
            observation_id="obs-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        claimed = await repo.claim_next_pending(now=now)
    assert claimed is not None
    assert claimed.observation_id == "obs-elig"
    await engine.dispose()


@pytest.mark.asyncio
async def test_oldest_lower_rank_wins_when_no_eligible_insert_is_pending() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    older = now - timedelta(hours=2)
    newer = now - timedelta(minutes=5)
    async with factory() as session:
        session.add(_trade(older, "obs-regime", featuring_reason="regime_unknown"))
        session.add(_trade(newer, "obs-hydrate", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-regime",
            trade_ts=older,
            enrichment_budget_version="b.v1",
            trigger="regime_upgrade",
            enqueued_at=older,
        )
        await repo.enqueue_work(
            observation_id="obs-hydrate",
            trade_ts=newer,
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=newer,
        )
        claimed = await repo.claim_next_pending(now=now)
    assert claimed is not None
    assert claimed.observation_id == "obs-regime"
    await engine.dispose()
