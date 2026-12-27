"""Shutdown drains featuring tasks before cancelling leftovers."""

from __future__ import annotations

import asyncio

import pytest

from polymarket_insider_tracker.ingestor.archive.featuring import (
    drain_featuring_background_tasks,
    track_background_task,
    tracked_featuring_task_count,
)


@pytest.mark.asyncio
async def test_drain_waits_for_finishing_task() -> None:
    finished = asyncio.Event()

    async def _finish() -> None:
        finished.set()

    before = tracked_featuring_task_count()
    track_background_task(asyncio.create_task(_finish()))
    assert tracked_featuring_task_count() == before + 1
    await drain_featuring_background_tasks(timeout=1.0)
    assert finished.is_set()
    assert tracked_featuring_task_count() == 0


@pytest.mark.asyncio
async def test_drain_cancels_task_that_exceeds_timeout() -> None:
    started = asyncio.Event()

    async def _hold() -> None:
        started.set()
        await asyncio.Event().wait()

    track_background_task(asyncio.create_task(_hold()))
    await asyncio.wait_for(started.wait(), timeout=1.0)
    await drain_featuring_background_tasks(timeout=0.01)
    assert tracked_featuring_task_count() == 0
