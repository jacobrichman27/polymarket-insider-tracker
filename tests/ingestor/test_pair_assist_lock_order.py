"""Pair-assist still writes sibling counterparties after stable same-tx locking."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import enrich_work_item
from polymarket_insider_tracker.ingestor.archive.enrichment_arms import default_arm_runners
from polymarket_insider_tracker.ingestor.archive.shared_arms import (
    apply_tape_pair_assist,
    lock_same_tx_trades,
)
from polymarket_insider_tracker.ingestor.archive.workers import is_deadlock
from polymarket_insider_tracker.storage.models import EnrichmentWorkItemModel, TradeModel
from tests.ingestor.featured_enrichment_harness import (
    market_row,
    memory_factory,
    stamp,
    trade_row,
)


async def _load(session: AsyncSession, observation_id: str) -> TradeModel:
    row = (
        await session.execute(select(TradeModel).where(TradeModel.observation_id == observation_id))
    ).scalar_one()
    return row


class _DeadlockError(Exception):
    sqlstate = "40P01"


@pytest.mark.asyncio
async def test_pair_assist_writes_siblings_with_stable_lock_order() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        later = trade_row(
            observation_id="obs-b",
            trade_ts=ts,
            wallet="0xbig",
            size="20000",
            side="BUY",
        )
        earlier = trade_row(
            observation_id="obs-a",
            trade_ts=ts,
            wallet="0xsmall",
            size="10",
            price="0.45",
            side="SELL",
        )
        session.add_all([later, earlier])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, later)
        assert wallets == ["0xsmall"]
        sibling = await _load(session, "obs-a")
        assert sibling.counterparty_wallets == ["0xbig"]
        await lock_same_tx_trades(session, later.transaction_hash)
    await engine.dispose()


@pytest.mark.asyncio
async def test_enrich_work_item_pair_assists_without_start_of_pass_lock() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        later = trade_row(
            observation_id="obs-b",
            trade_ts=ts,
            wallet="0xbig",
            size="20000",
            side="BUY",
        )
        earlier = trade_row(
            observation_id="obs-a",
            trade_ts=ts,
            wallet="0xsmall",
            size="10",
            price="0.45",
            side="SELL",
        )
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        session.add_all([later, earlier])
        work = EnrichmentWorkItemModel(
            observation_id="obs-b",
            trade_ts=ts,
            enrichment_budget_version="b.v1",
            status="running",
            trigger="insert_time",
            enqueued_at=ts,
        )
        session.add(work)
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        await enrich_work_item(session, work, archive=archive, runners=default_arm_runners())
        featured = await _load(session, "obs-b")
        sibling = await _load(session, "obs-a")
    assert featured.counterparty_wallets == ["0xsmall"]
    assert sibling.counterparty_wallets == ["0xbig"]
    await engine.dispose()


def test_deadlock_sqlstate_is_retryable() -> None:
    wrapped = RuntimeError("outer")
    wrapped.__cause__ = _DeadlockError("deadlock detected")
    assert is_deadlock(wrapped) is True
    assert is_deadlock(RuntimeError("other")) is False
