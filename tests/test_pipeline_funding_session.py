"""Funding persistence must not hold a DB session across Polygon RPC."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import polymarket_insider_tracker.pipeline as pipeline_mod
from polymarket_insider_tracker.detector.models import FreshWalletSignal
from polymarket_insider_tracker.pipeline import Pipeline
from polymarket_insider_tracker.profiler.models import FundingChain
from tests.fakes import make_test_settings


class _SessionGate:
    depth = 0


class _DepthSessionHost:
    """Open sqlite sessions and record whether a session is currently held."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    @asynccontextmanager
    async def get_async_session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self._factory() as session:
            _SessionGate.depth += 1
            try:
                yield session
            finally:
                _SessionGate.depth -= 1


class _FakeRepo:
    def __init__(self, session: object) -> None:
        del session

    async def upsert(self, dto: object) -> None:
        del dto

    async def insert_many(self, rows: object) -> None:
        del rows


class _SessionAwareTracer:
    def __init__(self) -> None:
        self.depths: list[int] = []

    async def trace(self, address: str) -> FundingChain:
        self.depths.append(_SessionGate.depth)
        return FundingChain(target_address=address, chain=[])


async def test_funding_trace_runs_outside_db_session(
    monkeypatch: pytest.MonkeyPatch, fresh_wallet_signal: FreshWalletSignal
) -> None:
    monkeypatch.setattr(pipeline_mod, "WalletRepository", _FakeRepo)
    monkeypatch.setattr(pipeline_mod, "FundingRepository", _FakeRepo)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    pipeline = Pipeline(make_test_settings())
    tracer = _SessionAwareTracer()
    pipeline.bind_session_host(_DepthSessionHost(factory))
    pipeline.bind_funding_tracer(tracer)
    _SessionGate.depth = 0
    try:
        await pipeline.persist_wallet_and_funding(fresh_wallet_signal)
    finally:
        await engine.dispose()
    assert tracer.depths == [0]
