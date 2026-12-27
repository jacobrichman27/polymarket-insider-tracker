"""Market-grain warm + process-scoped Decisions budget (never per fill)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive import workers as workers_mod
from polymarket_insider_tracker.ingestor.archive.decisions_client import (
    BudgetGate,
    HttpxDecisionsClient,
)
from polymarket_insider_tracker.ingestor.archive.knowability import KNOWABILITY_POLICY_VERSION
from polymarket_insider_tracker.ingestor.archive.workers import (
    MarketWarmCoordinator,
    build_warm_coordinator,
    schedule_market_warm,
    warm_market_metadata,
)
from polymarket_insider_tracker.storage.models import Base, MarketVersionModel
from tests.test_config import env_context


class _SessionDb:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    @asynccontextmanager
    async def get_async_session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self._factory() as session:
            yield session


def _archive(**extra: str) -> ArchiveSettings:
    env = {
        "DATABASE_URL": "postgresql+psycopg://user:pass@localhost/db",
        "ARCHIVE_ENABLED": "true",
        "ARCHIVE_KNOWABILITY_MODEL_ENABLED": "false",
        **extra,
    }
    with env_context(env, clear=True):
        return ArchiveSettings()


def _gamma(condition_id: str) -> dict[str, object]:
    return {
        "conditionId": condition_id,
        "question": f"Question for {condition_id}?",
        "outcomes": '["Yes", "No"]',
        "clobTokenIds": '["t0", "t1"]',
    }


async def _memory_db() -> tuple[AsyncEngine, _SessionDb, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, _SessionDb(factory), factory


@pytest.mark.asyncio
async def test_second_warm_skips_gamma_fetch_when_market_exists() -> None:
    engine, db, factory = await _memory_db()
    archive = _archive()
    fetches = 0

    async def fetch(condition_id: str) -> dict[str, object]:
        nonlocal fetches
        fetches += 1
        return _gamma(condition_id)

    coord = build_warm_coordinator(archive)
    assert await warm_market_metadata(
        db, condition_id="c1", archive=archive, coordinator=coord, fetch_market=fetch
    )
    assert await warm_market_metadata(
        db, condition_id="c1", archive=archive, coordinator=coord, fetch_market=fetch
    )
    assert fetches == 1
    async with factory() as session:
        rows = list((await session.execute(select(MarketVersionModel))).scalars().all())
    assert len(rows) == 1
    await engine.dispose()


@pytest.mark.asyncio
async def test_legacy_policy_only_market_rewarms_under_current_policy() -> None:
    engine, db, factory = await _memory_db()
    archive = _archive()
    stamp = datetime(2026, 11, 20, 12, 0, 0, tzinfo=UTC)
    async with factory() as session:
        session.add(
            MarketVersionModel(
                condition_id="c-legacy",
                known_at=stamp,
                token_outcomes={"t0": {"outcome": "Yes", "outcome_index": 0}},
                question="old",
                series_slug=None,
                info_knowability_regime="always_latent",
                knowable_from=None,
                knowability_label_source="test",
                knowability_policy_version="knowability.v1",
                source_version="gamma",
                raw_market_json=None,
            )
        )
        await session.commit()
    fetches = 0

    async def fetch(condition_id: str) -> dict[str, object]:
        nonlocal fetches
        fetches += 1
        return _gamma(condition_id)

    assert await warm_market_metadata(
        db, condition_id="c-legacy", archive=archive, fetch_market=fetch
    )
    assert fetches == 1
    async with factory() as session:
        rows = list((await session.execute(select(MarketVersionModel))).scalars().all())
        versions = {row.knowability_policy_version for row in rows}
    assert "knowability.v1" in versions
    assert KNOWABILITY_POLICY_VERSION in versions
    await engine.dispose()


@pytest.mark.asyncio
async def test_schedule_dedupes_in_flight_same_condition() -> None:
    engine, db, _factory = await _memory_db()
    archive = _archive()
    started = asyncio.Event()
    release = asyncio.Event()
    fetches = 0
    coord = build_warm_coordinator(archive)

    async def slow_fetch(condition_id: str) -> dict[str, object]:
        nonlocal fetches
        fetches += 1
        started.set()
        await release.wait()
        return _gamma(condition_id)

    loop = asyncio.get_running_loop()
    schedule_market_warm(
        loop, db, condition_id="c1", archive=archive, coordinator=coord, fetch_market=slow_fetch
    )
    schedule_market_warm(
        loop, db, condition_id="c1", archive=archive, coordinator=coord, fetch_market=slow_fetch
    )
    await asyncio.wait_for(started.wait(), timeout=1.0)
    release.set()
    await asyncio.sleep(0.05)
    assert fetches == 1
    await engine.dispose()


def test_shared_budget_gate_accumulates_across_clients() -> None:
    gate = BudgetGate(max_calls_per_day=1)
    coord = MarketWarmCoordinator(budget=gate)
    assert coord.budget.allow("2026-11-25") is True
    coord.budget.record_success()
    assert coord.budget.allow("2026-11-25") is False


@pytest.mark.asyncio
async def test_shared_coordinator_budget_blocks_second_model_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, db, factory = await _memory_db()
    archive = _archive(
        ARCHIVE_KNOWABILITY_MODEL_ENABLED="true",
        ARCHIVE_KNOWABILITY_MODEL_API_KEY="sk-test",
        ARCHIVE_KNOWABILITY_MODEL_MAX_CALLS_PER_DAY="1",
    )
    posts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal posts
        del request
        posts += 1
        return httpx.Response(
            200,
            json={
                "model": "gpt-6-luna",
                "answers": [
                    {
                        "type": "choice",
                        "name": "knowability_regime",
                        "choice": "private_edge_possible",
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)

    def client_for(
        archive_settings: ArchiveSettings, *, budget: BudgetGate
    ) -> HttpxDecisionsClient:
        key = archive_settings.knowability_model_api_key
        assert key is not None
        return HttpxDecisionsClient(
            api_key=key.get_secret_value(),
            budget=budget,
            transport=transport,
        )

    monkeypatch.setattr(workers_mod, "_decisions_client", client_for)
    coord = build_warm_coordinator(archive)

    async def fetch_a(_cid: str) -> dict[str, object]:
        return _gamma("a")

    async def fetch_b(_cid: str) -> dict[str, object]:
        return _gamma("b")

    await warm_market_metadata(
        db, condition_id="a", archive=archive, coordinator=coord, fetch_market=fetch_a
    )
    await warm_market_metadata(
        db, condition_id="b", archive=archive, coordinator=coord, fetch_market=fetch_b
    )
    assert posts == 1
    async with factory() as session:
        rows = list((await session.execute(select(MarketVersionModel))).scalars().all())
    assert len(rows) == 2
    await engine.dispose()


@pytest.mark.asyncio
async def test_warm_falls_back_to_token_when_condition_id_misses() -> None:
    engine, db, factory = await _memory_db()
    archive = _archive()
    ordinary = "0x017d7dd74be91c6f84a1054dd67ad76980000000000000000000000000000000"

    async def miss_condition(_condition_id: str) -> dict[str, object] | None:
        return None

    async def hit_token(token_id: str) -> dict[str, object]:
        assert token_id == "t0"
        return _gamma(ordinary)

    assert await warm_market_metadata(
        db,
        condition_id=ordinary,
        archive=archive,
        fetch_market=miss_condition,
        token_id="t0",
        fetch_market_by_token=hit_token,
    )
    async with factory() as session:
        row = (
            await session.execute(
                select(MarketVersionModel).where(MarketVersionModel.condition_id == ordinary)
            )
        ).scalar_one()
    assert row.condition_id == ordinary
    await engine.dispose()
