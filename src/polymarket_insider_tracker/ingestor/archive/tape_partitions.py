"""Create upcoming daily trades partitions without changing fail-closed inserts."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.archive_defaults import DEFAULT_TAPE_PARTITION_FUTURE_DAYS

__all__ = [
    "ensure_tape_partitions",
    "partition_days",
    "partition_name",
]


def partition_name(day: date) -> str:
    return f"trades_{day.strftime('%Y%m%d')}"


def partition_days(
    *, today: date, future_days: int = DEFAULT_TAPE_PARTITION_FUTURE_DAYS
) -> list[date]:
    start = today - timedelta(days=1)
    count = future_days + 2
    return [start + timedelta(days=offset) for offset in range(count)]


async def ensure_tape_partitions(
    session: AsyncSession,
    *,
    today: date | None = None,
    future_days: int = DEFAULT_TAPE_PARTITION_FUTURE_DAYS,
) -> int:
    """Create yesterday-through-future daily partitions. SQLite test DBs skip this."""
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return 0
    created = 0
    stamp = today or datetime.now(UTC).date()
    for day in partition_days(today=stamp, future_days=future_days):
        created += await _create_daily_partition(session, day)
    return created


async def _create_daily_partition(session: AsyncSession, day: date) -> int:
    name = partition_name(day)
    start = datetime(day.year, day.month, day.day, tzinfo=UTC)
    end = start + timedelta(days=1)
    await session.execute(
        text(
            f"CREATE TABLE IF NOT EXISTS {name} PARTITION OF trades "
            f"FOR VALUES FROM ('{start.strftime('%Y-%m-%d %H:%M:%S+00')}') "
            f"TO ('{end.strftime('%Y-%m-%d %H:%M:%S+00')}')"
        )
    )
    return 1
