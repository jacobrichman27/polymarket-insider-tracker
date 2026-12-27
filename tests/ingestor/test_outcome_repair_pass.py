"""Outcome repair loads oldest pending post-cutover rows and continues full batches."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from polymarket_insider_tracker.archive_defaults import DEFAULT_OUTCOME_REPAIR_BATCH_SIZE
from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.markets import append_market_version
from polymarket_insider_tracker.ingestor.archive.repair_kpi import OutcomeRepairHealthSignals
from polymarket_insider_tracker.ingestor.archive.workers import repair_loop, run_repair_pass
from polymarket_insider_tracker.storage.models import ArchiveCollectorStateModel, Base, TradeModel
from tests.test_config import env_context


class _SessionDb:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    @asynccontextmanager
    async def get_async_session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self._factory() as session:
            yield session


def _archive(*, repair: bool = True) -> ArchiveSettings:
    with env_context(
        {
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost/db",
            "ARCHIVE_ENABLED": "true",
            "ARCHIVE_OUTCOME_REPAIR_ENABLED": "true" if repair else "false",
        },
        clear=True,
    ):
        return ArchiveSettings()


def _trade(
    *,
    observed_at: datetime,
    observation_id: str,
    outcome: str | None = None,
    outcome_index: int | None = 999,
) -> TradeModel:
    return TradeModel(
        trade_ts=observed_at,
        observation_id=observation_id,
        observed_at=observed_at,
        archive_start_at=observed_at,
        source_id="src",
        transaction_hash=f"0x{observation_id}",
        proxy_wallet="0xabc",
        condition_id="c1",
        token_id="tok",
        outcome=outcome,
        outcome_index=outcome_index,
        side="BUY",
        price=Decimal("0.5"),
        size_shares=Decimal("1"),
        notional_usdc=Decimal("0.5"),
        source="api",
        neg_risk=None,
        outcome_repair_status="not_attempted",
        outcome_repaired=None,
        outcome_index_repaired=None,
        receipt_status="unknown",
        info_knowability_regime=None,
        knowability_label_source=None,
        raw_row_json=None,
    )


async def _memory() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession], _SessionDb]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, factory, _SessionDb(factory)


async def _seed(
    factory: async_sessionmaker[AsyncSession],
    *,
    cutover: datetime,
    rows: list[TradeModel],
) -> None:
    async with factory() as session:
        session.add(
            ArchiveCollectorStateModel(
                source_id="src",
                archive_start_at=cutover,
                raw_retention=True,
                repair_enabled_at=cutover,
                updated_at=cutover,
            )
        )
        await append_market_version(
            session,
            condition_id="c1",
            token_outcomes={"tok": {"outcome": "Yes", "outcome_index": 0}},
            known_at=cutover,
        )
        session.add_all(rows)
        await session.commit()


async def _status(factory: async_sessionmaker[AsyncSession], observation_id: str) -> str:
    async with factory() as session:
        row = (
            await session.execute(
                select(TradeModel).where(TradeModel.observation_id == observation_id)
            )
        ).scalar_one()
        return str(row.outcome_repair_status)


async def _ok_count(factory: async_sessionmaker[AsyncSession]) -> int:
    async with factory() as session:
        rows = list((await session.execute(select(TradeModel))).scalars().all())
    return sum(1 for row in rows if row.outcome_repair_status == "ok")


@pytest.mark.asyncio
async def test_repair_pass_repairs_oldest_post_cutover_row_first() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    older = cutover + timedelta(minutes=1)
    newer = cutover + timedelta(minutes=2)
    await _seed(
        factory,
        cutover=cutover,
        rows=[
            _trade(observed_at=cutover - timedelta(hours=1), observation_id="pre"),
            _trade(observed_at=newer, observation_id="newer"),
            _trade(observed_at=older, observation_id="older"),
        ],
    )
    attempted = await run_repair_pass(db, source_id="src", archive=_archive(), limit=1)
    assert attempted == 1
    assert await _status(factory, "older") == "ok"
    assert await _status(factory, "newer") == "not_attempted"
    assert await _status(factory, "pre") == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_repair_pass_default_batch_is_two_hundred() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    rows = [
        _trade(observed_at=cutover + timedelta(seconds=index), observation_id=f"obs-{index:03d}")
        for index in range(DEFAULT_OUTCOME_REPAIR_BATCH_SIZE + 1)
    ]
    await _seed(factory, cutover=cutover, rows=rows)
    attempted = await run_repair_pass(db, source_id="src", archive=_archive())
    assert attempted == DEFAULT_OUTCOME_REPAIR_BATCH_SIZE
    assert await _status(factory, "obs-000") == "ok"
    leftover = f"obs-{DEFAULT_OUTCOME_REPAIR_BATCH_SIZE:03d}"
    assert await _status(factory, leftover) == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_repair_pass_skips_when_repair_disabled() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    await _seed(
        factory,
        cutover=cutover,
        rows=[_trade(observed_at=cutover + timedelta(minutes=1), observation_id="thin")],
    )
    attempted = await run_repair_pass(db, source_id="src", archive=_archive(repair=False))
    assert attempted == 0
    assert await _status(factory, "thin") == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_full_repair_batch_continues_without_interval_wait() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    rows = [
        _trade(observed_at=cutover + timedelta(seconds=index), observation_id=f"obs-{index:03d}")
        for index in range(DEFAULT_OUTCOME_REPAIR_BATCH_SIZE + 1)
    ]
    await _seed(factory, cutover=cutover, rows=rows)
    stop = asyncio.Event()
    task = asyncio.create_task(
        repair_loop(
            db,
            source_id="src",
            archive=_archive(),
            stop_event=stop,
            health=OutcomeRepairHealthSignals(),
            interval_seconds=5.0,
        )
    )
    await _await_ok_count(factory, DEFAULT_OUTCOME_REPAIR_BATCH_SIZE + 1, timeout=4.0)
    stop.set()
    await asyncio.wait_for(task, timeout=1.0)
    await engine.dispose()


@pytest.mark.asyncio
async def test_partial_repair_batch_waits_interval_before_next_pass() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    await _seed(
        factory,
        cutover=cutover,
        rows=[_trade(observed_at=cutover + timedelta(minutes=1), observation_id="thin")],
    )
    stop = asyncio.Event()
    task = asyncio.create_task(
        repair_loop(
            db,
            source_id="src",
            archive=_archive(),
            stop_event=stop,
            health=OutcomeRepairHealthSignals(),
            interval_seconds=5.0,
        )
    )
    await _await_ok_count(factory, 1, timeout=1.0)
    await asyncio.sleep(0.2)
    assert await _ok_count(factory) == 1
    stop.set()
    await asyncio.wait_for(task, timeout=1.0)
    await engine.dispose()


async def _await_ok_count(
    factory: async_sessionmaker[AsyncSession], expected: int, *, timeout: float
) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if await _ok_count(factory) >= expected:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"repaired count stayed below {expected}")


@pytest.mark.asyncio
async def test_repair_pass_skips_rows_until_a_market_exists() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    async with factory() as session:
        session.add(
            ArchiveCollectorStateModel(
                source_id="src",
                archive_start_at=cutover,
                raw_retention=True,
                repair_enabled_at=cutover,
                updated_at=cutover,
            )
        )
        session.add(_trade(observed_at=cutover + timedelta(minutes=1), observation_id="waiting"))
        await session.commit()
    attempted = await run_repair_pass(db, source_id="src", archive=_archive())
    assert attempted == 0
    assert await _status(factory, "waiting") == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_repair_pass_requeues_unrepaired_once_market_exists() -> None:
    engine, factory, db = await _memory()
    cutover = datetime(2026, 11, 27, 14, 45, 2, tzinfo=UTC)
    trade = _trade(observed_at=cutover + timedelta(minutes=1), observation_id="late-map")
    trade.outcome_repair_status = "unrepaired"
    await _seed(factory, cutover=cutover, rows=[trade])
    attempted = await run_repair_pass(db, source_id="src", archive=_archive())
    assert attempted == 1
    assert await _status(factory, "late-map") == "ok"
    await engine.dispose()
