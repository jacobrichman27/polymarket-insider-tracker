"""Eligible insert drain keeps one worker for hydrate/regime while backlog remains."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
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


def _trade(trade_ts: datetime, observation_id: str, *, featuring_reason: str) -> TradeModel:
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
async def test_reserved_slot_claims_hydrate_when_eligible_inserts_fill_other_workers() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        for index in range(3):
            observation_id = f"run-{index}"
            session.add(_trade(now, observation_id, featuring_reason="eligible"))
            await session.flush()
            work = await repo.enqueue_work(
                observation_id=observation_id,
                trade_ts=now,
                enrichment_budget_version="b.v1",
                trigger="insert_time",
                enqueued_at=now,
            )
            assert work is not None
            work.status = "running"
            work.started_at = now
        session.add(_trade(now, "pending-elig", featuring_reason="eligible"))
        session.add(
            _trade(now - timedelta(minutes=1), "pending-hydrate", featuring_reason="eligible")
        )
        await session.flush()
        await repo.enqueue_work(
            observation_id="pending-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now - timedelta(minutes=1),
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now - timedelta(minutes=1),
        )
        claimed = await repo.claim_next_pending(now=now, concurrency=4)
    assert claimed is not None
    assert claimed.observation_id == "pending-hydrate"
    await engine.dispose()


@pytest.mark.asyncio
async def test_eligible_insert_still_wins_when_reserved_slot_is_free() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        session.add(_trade(now, "pending-elig", featuring_reason="eligible"))
        session.add(_trade(now, "pending-hydrate", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="pending-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now,
        )
        claimed = await repo.claim_next_pending(now=now, concurrency=4)
        serial = await repo.claim_next_pending(now=now, concurrency=1)
    assert claimed is not None
    assert claimed.observation_id == "pending-elig"
    assert serial is not None
    assert serial.observation_id == "pending-hydrate"
    await engine.dispose()


@pytest.mark.asyncio
async def test_committed_running_inserts_reserve_hydrate_across_sessions(tmp_path: Path) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'drain.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        for index in range(3):
            observation_id = f"run-{index}"
            session.add(_trade(now, observation_id, featuring_reason="eligible"))
            await session.flush()
            work = await repo.enqueue_work(
                observation_id=observation_id,
                trade_ts=now,
                enrichment_budget_version="b.v1",
                trigger="insert_time",
                enqueued_at=now,
            )
            assert work is not None
            claimed = await repo.claim_next_pending(now=now, concurrency=4)
            assert claimed is not None
        session.add(_trade(now, "pending-elig", featuring_reason="eligible"))
        session.add(_trade(now, "pending-hydrate", featuring_reason="eligible"))
        await session.flush()
        await repo.enqueue_work(
            observation_id="pending-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now,
        )
        await session.commit()
    async with factory() as session:
        claimed = await FeaturingEnrichmentRepository(session).claim_next_pending(
            now=now, concurrency=4
        )
    assert claimed is not None
    assert claimed.observation_id == "pending-hydrate"
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_skips_same_tx_sibling_while_first_fill_is_running() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        first = _trade(now, "sib-a", featuring_reason="eligible")
        second = _trade(now, "sib-b", featuring_reason="eligible")
        first.transaction_hash = "0xsame"
        second.transaction_hash = "0xsame"
        session.add_all([first, second])
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="sib-a",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="sib-b",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        claimed = await repo.claim_next_pending(now=now)
        blocked = await repo.claim_next_pending(now=now)
        assert claimed is not None
        await repo.complete_work(claimed.work_id, finished_at=now)
        sibling = await repo.claim_next_pending(now=now)
    assert claimed.observation_id == "sib-a"
    assert blocked is None
    assert sibling is not None
    assert sibling.observation_id == "sib-b"
    await engine.dispose()


@pytest.mark.asyncio
async def test_claim_allows_two_running_fills_from_different_transactions() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        session.add(_trade(now, "tx-a", featuring_reason="eligible"))
        session.add(_trade(now, "tx-b", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        await repo.enqueue_work(
            observation_id="tx-a",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="tx-b",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        first = await repo.claim_next_pending(now=now)
        second = await repo.claim_next_pending(now=now)
    assert first is not None
    assert second is not None
    assert {first.observation_id, second.observation_id} == {"tx-a", "tx-b"}
    await engine.dispose()


@pytest.mark.asyncio
async def test_reserved_slot_prefers_regime_over_hydrate_while_insert_is_behind() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        for index in range(3):
            observation_id = f"run-{index}"
            session.add(_trade(now, observation_id, featuring_reason="eligible"))
            await session.flush()
            work = await repo.enqueue_work(
                observation_id=observation_id,
                trade_ts=now,
                enrichment_budget_version="b.v1",
                trigger="insert_time",
                enqueued_at=now,
            )
            assert work is not None
            work.status = "running"
            work.started_at = now
        session.add(_trade(now, "pending-elig", featuring_reason="eligible"))
        session.add(
            _trade(now - timedelta(minutes=2), "pending-hydrate", featuring_reason="eligible")
        )
        session.add(
            _trade(now - timedelta(minutes=1), "pending-regime", featuring_reason="regime_unknown")
        )
        await session.flush()
        await repo.enqueue_work(
            observation_id="pending-elig",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now - timedelta(minutes=2),
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now - timedelta(minutes=2),
        )
        await repo.enqueue_work(
            observation_id="pending-regime",
            trade_ts=now - timedelta(minutes=1),
            enrichment_budget_version="b.v1",
            trigger="regime_upgrade",
            enqueued_at=now - timedelta(minutes=1),
        )
        claimed = await repo.claim_next_pending(now=now, concurrency=4)
    assert claimed is not None
    assert claimed.observation_id == "pending-regime"
    await engine.dispose()


@pytest.mark.asyncio
async def test_stale_running_work_returns_to_pending() -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    stale = now - timedelta(minutes=10)
    async with factory() as session:
        session.add(_trade(now, "obs-stale", featuring_reason="eligible"))
        await session.commit()
        repo = FeaturingEnrichmentRepository(session)
        work = await repo.enqueue_work(
            observation_id="obs-stale",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=stale,
        )
        assert work is not None
        claimed = await repo.claim_next_pending(now=stale)
        assert claimed is not None
        recovered = await repo.requeue_stale_running(cutoff=now - timedelta(minutes=5))
        assert recovered == 1
        again = await repo.claim_next_pending(now=now)
    assert again is not None
    assert again.observation_id == "obs-stale"
    await engine.dispose()


async def _fill_reserved_inserts(
    session: AsyncSession,
    repo: FeaturingEnrichmentRepository,
    now: datetime,
) -> None:
    for index in range(3):
        observation_id = f"run-{index}"
        session.add(_trade(now, observation_id, featuring_reason="eligible"))
        await session.flush()
        work = await repo.enqueue_work(
            observation_id=observation_id,
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="insert_time",
            enqueued_at=now,
        )
        assert work is not None
        work.status = "running"
        work.started_at = now
    session.add(_trade(now, "pending-elig", featuring_reason="eligible"))
    await session.flush()
    await repo.enqueue_work(
        observation_id="pending-elig",
        trade_ts=now,
        enrichment_budget_version="b.v1",
        trigger="insert_time",
        enqueued_at=now,
    )


@pytest.mark.asyncio
async def test_reserved_slot_skips_work_rejected_by_same_tx_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        await _fill_reserved_inserts(session, repo, now)
        session.add(
            _trade(now - timedelta(minutes=2), "pending-hydrate", featuring_reason="eligible")
        )
        session.add(
            _trade(now - timedelta(minutes=1), "pending-regime", featuring_reason="eligible")
        )
        await session.flush()
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now - timedelta(minutes=2),
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now - timedelta(minutes=2),
        )
        await repo.enqueue_work(
            observation_id="pending-regime",
            trade_ts=now - timedelta(minutes=1),
            enrichment_budget_version="b.v1",
            trigger="regime_upgrade",
            enqueued_at=now - timedelta(minutes=1),
        )
        real_allow = repo.same_tx_claim_allowed
        seen = {"count": 0}

        async def allow(work: EnrichmentWorkItemModel) -> bool:
            seen["count"] += 1
            if seen["count"] == 1:
                return False
            return await real_allow(work)

        monkeypatch.setattr(repo, "same_tx_claim_allowed", allow)
        claimed = await repo.claim_next_pending(now=now, concurrency=4)
    assert claimed is not None
    assert claimed.observation_id == "pending-hydrate"
    await engine.dispose()


@pytest.mark.asyncio
async def test_reserved_slot_uses_skip_locked_on_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = await _memory()
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    async with factory() as session:
        repo = FeaturingEnrichmentRepository(session)
        await _fill_reserved_inserts(session, repo, now)
        session.add(_trade(now, "pending-hydrate", featuring_reason="eligible"))
        await session.flush()
        await repo.enqueue_work(
            observation_id="pending-hydrate",
            trade_ts=now,
            enrichment_budget_version="b.v1",
            trigger="hydrate_upgrade",
            enqueued_at=now,
        )

        class _PostgresDialect:
            name = "postgresql"

        class _PostgresBind:
            dialect = _PostgresDialect()

        real_execute = session.execute

        async def execute(statement: Executable, *args: Any, **kwargs: Any) -> object:
            if "pg_advisory_xact_lock" in str(statement) or "jit = off" in str(statement):
                return await real_execute(text("SELECT 1"))
            return await real_execute(statement, *args, **kwargs)

        monkeypatch.setattr(session, "get_bind", lambda: _PostgresBind())
        monkeypatch.setattr(session, "execute", execute)
        claimed = await repo.claim_next_pending(now=now, concurrency=4)
    assert claimed is not None
    assert claimed.observation_id == "pending-hydrate"
    await engine.dispose()
