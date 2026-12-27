"""Daily tape partition names stay on UTC date arithmetic."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from polymarket_insider_tracker.ingestor.archive.tape_partitions import (
    ensure_tape_partitions,
    partition_days,
    partition_name,
)
from polymarket_insider_tracker.storage.models import Base


def test_partition_name_uses_utc_day() -> None:
    assert partition_name(date(2026, 12, 26)) == "trades_20261226"


def test_partition_days_cover_yesterday_through_future_horizon() -> None:
    days = partition_days(today=date(2026, 12, 26), future_days=7)
    assert days[0] == date(2026, 12, 25)
    assert days[-1] == date(2027, 1, 2)
    assert len(days) == 9


@pytest.mark.asyncio
async def test_sqlite_partition_ensure_is_a_noop() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        assert isinstance(session, AsyncSession)
        assert await ensure_tape_partitions(session, today=date(2026, 12, 26)) == 0
    await engine.dispose()
