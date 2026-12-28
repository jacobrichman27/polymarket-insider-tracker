"""Cover featuring work-item claim/complete and arm-status edges."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.sql.base import Executable

from polymarket_insider_tracker.storage.models import Base, EnrichmentWorkItemModel, TradeModel
from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository


def _trade(
    trade_ts: datetime,
    observation_id: str = "obs-life",
    *,
    featuring_reason: str | None = "eligible",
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
async def test_claim_empty_then_enqueue_dedupe() -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        assert await repo.claim_next_pending(now=now) is None
        first = await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        assert first is not None
        dup = await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        assert dup is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_enqueue_rematerialize_uses_retry_trigger() -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        first = await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        assert first is not None
        remat = await repo.enqueue_rematerialize(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            enqueued_at=now,
        )
        assert remat is not None
        assert remat.trigger == "retry"
        again = await repo.enqueue_rematerialize(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            enqueued_at=now,
        )
        assert again is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_prefers_insert_time_over_older_regime_upgrade() -> None:
    engine, factory = await _memory()
    newer = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    older = newer - timedelta(seconds=30)
    async with factory() as session:
        session.add(_trade(older, "obs-upgrade"))
        session.add(_trade(newer, "obs-live"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-upgrade",
            trade_ts=older,
            enrichment_budget_version="b.v1",
            trigger="regime_upgrade",
            enqueued_at=older,
        )
        await repo.enqueue_work(
            observation_id="obs-live",
            trade_ts=newer,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=newer,
        )
        claimed = await repo.claim_next_pending(now=newer)
        assert claimed is not None
        assert claimed.observation_id == "obs-live"
        assert claimed.trigger == "insert_time"
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_prefers_eligible_insert_over_older_control() -> None:
    """S-023: eligible live work before classifier_control catch-up samples."""
    engine, factory = await _memory()
    newer = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    older = newer - timedelta(seconds=30)
    async with factory() as session:
        session.add(_trade(older, "obs-control", featuring_reason="classifier_control"))
        session.add(_trade(newer, "obs-elig", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-control",
            trade_ts=older,
            enrichment_budget_version="b.v1",
            trigger="classifier_control",
            enqueued_at=older,
        )
        await repo.enqueue_work(
            observation_id="obs-elig",
            trade_ts=newer,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=newer,
        )
        claimed = await repo.claim_next_pending(now=newer)
        assert claimed is not None
        assert claimed.observation_id == "obs-elig"
        assert claimed.trigger == "insert_time"
        assert await repo.count_pending_insert_time() == 0
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_next_pending_uses_skip_locked_on_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await session.commit()

        class _PostgresDialect:
            name = "postgresql"

        class _PostgresBind:
            dialect = _PostgresDialect()

        real_execute = session.execute

        async def execute(statement: Executable, *args: Any, **kwargs: Any) -> object:
            if "pg_advisory_xact_lock" in str(statement) or "jit = off" in str(statement):
                return await real_execute(text("SELECT 1"))
            return await real_execute(statement, *args, **kwargs)

        session.add(_trade(now, "obs-life"))
        await session.commit()
        monkeypatch.setattr(session, "get_bind", lambda: _PostgresBind())
        monkeypatch.setattr(session, "execute", execute)
        claimed = await repo.claim_next_pending(now=now)
        assert claimed is not None
        assert claimed.observation_id == "obs-life"
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_complete_and_missing_work() -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        claimed = await repo.claim_next_pending(now=now)
        assert claimed is not None
        await repo.complete_work(claimed.work_id, finished_at=now)
        await session.commit()
        assert claimed.status == "completed"
        assert await repo.claim_next_pending(now=now) is None
        await repo.complete_work(9_999_999, finished_at=now)
        await repo.release_running_work(9_999_999)
    await engine.dispose()


@pytest.mark.asyncio
async def test_release_running_work_returns_claim_to_pending() -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-life",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        claimed = await repo.claim_next_pending(now=now)
        assert claimed is not None
        await repo.release_running_work(int(claimed.work_id))
        released = await repo.claim_next_pending(now=now)
        assert released is not None
        await repo.complete_work(released.work_id, finished_at=now)
        await repo.release_running_work(int(released.work_id))
    await engine.dispose()


@pytest.mark.asyncio
async def test_requeue_stale_running_rejects_non_cursor_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)

        async def execute(_statement: object, *_args: object, **_kwargs: object) -> object:
            return object()

        monkeypatch.setattr(session, "execute", execute)
        with pytest.raises(TypeError, match="not a cursor result"):
            await repo.requeue_stale_running(cutoff=now)
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_skips_work_rejected_by_same_tx_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    later = now + timedelta(seconds=1)
    async with factory() as session:
        session.add(_trade(now, "obs-first"))
        session.add(_trade(later, "obs-second"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="obs-first",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="obs-second",
            trade_ts=later,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=later,
        )
        real_allow = repo.same_tx_claim_allowed
        seen = {"count": 0}

        async def allow(work: EnrichmentWorkItemModel) -> bool:
            seen["count"] += 1
            if seen["count"] == 1:
                return False
            return await real_allow(work)

        monkeypatch.setattr(repo, "same_tx_claim_allowed", allow)
        claimed = await repo.claim_next_pending(now=now)
        assert claimed is not None
        assert claimed.observation_id == "obs-second"
    await engine.dispose()


@pytest.mark.asyncio
async def test_arm_status_missing_and_partial() -> None:
    engine, factory = await _memory()
    now = datetime.now(UTC)
    async with factory() as session:
        session.add(_trade(now))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.update_arm_statuses(observation_id="missing", trade_ts=now, gamma_status="ok")
        await repo.update_arm_statuses(
            observation_id="obs-life", trade_ts=now, receipt_status="pending"
        )
        await repo.update_arm_statuses(observation_id="obs-life", trade_ts=now, gamma_status="ok")
        await session.commit()
        trade = await session.get(TradeModel, {"trade_ts": now, "observation_id": "obs-life"})
        assert trade is not None
        assert trade.receipt_status == "pending"
        assert trade.gamma_enrichment_status == "ok"
    await engine.dispose()
