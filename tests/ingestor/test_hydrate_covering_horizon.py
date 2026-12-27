"""Hydrate covering requires a walked fill horizon, not a last-trade fallback."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    FULLY_ENRICHED,
    load_hydrate_funding_snapshot,
    wallet_as_of_trade,
    wallet_covers_trade,
)
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import run_hydrate_arm
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
    HydrateJsonFetcher,
    HydrateWalkResult,
    walk_lifetime_hydrate,
)
from polymarket_insider_tracker.storage.models import ArchiveWalletModel
from tests.ingestor.featured_enrichment_harness import market_row, memory_factory, stamp, trade_row

_WALLET = "0xhorizon00000000000000000000000000000001"


def _wallet_row(
    *,
    known_at: object,
    status: str,
    horizon: object | None,
    payload: dict[str, object] | None = None,
    first_trade: bool | None = False,
) -> ArchiveWalletModel:
    return ArchiveWalletModel(
        proxy_wallet=_WALLET,
        known_at=known_at,
        wallet_hydrate_status=status,
        lifetime_is_first_trade=first_trade,
        payload=payload
        or {
            "source": "data_api_v2",
            "trade_count": 3,
            "market_count": 1,
            "first_trade_ts": 1,
            "last_trade_ts": None,
            "lifetime_volume_usdc": 1.0,
            "resolved_bets": 0,
            "wins": 0,
            "expected_wins": 0.0,
            "realized_pnl_sum": 0.0,
            "cost_basis_sum": 0.0,
            "closed_sort": "timestamp_asc",
            "truncated": status == "partial",
        },
        event_horizon_at=horizon,
    )


async def _assert_walk_horizon(
    *,
    fetch_json: HydrateJsonFetcher,
    expected_status: str,
    trade_ts: datetime,
    page_budget: int,
) -> None:
    result = await walk_lifetime_hydrate(
        proxy_wallet=_WALLET,
        trade_ts=trade_ts,
        page_budget=page_budget,
        fetch_json=fetch_json,
    )
    assert result.status == expected_status
    assert result.event_horizon_at == trade_ts


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def test_null_horizon_does_not_cover_when_last_trade_clock_is_missing() -> None:
    ts = stamp()
    trade = trade_row(observation_id="obs-null", trade_ts=ts, wallet=_WALLET)
    wallet = _wallet_row(known_at=ts, status="partial", horizon=None)
    assert wallet_covers_trade(wallet, trade) is False


def test_last_trade_clock_is_not_coverage_proof() -> None:
    ts = stamp()
    trade = trade_row(observation_id="obs-last", trade_ts=ts, wallet=_WALLET)
    payload: dict[str, object] = {
        "source": "data_api_v2",
        "last_trade_ts": int((ts - timedelta(hours=1)).timestamp()),
        "truncated": True,
    }
    wallet = _wallet_row(known_at=ts, status="partial", horizon=None, payload=payload)
    assert wallet_covers_trade(wallet, trade) is False


def test_horizon_covers_only_when_set_and_not_after_fill() -> None:
    ts = stamp()
    trade = trade_row(observation_id="obs-set", trade_ts=ts, wallet=_WALLET)
    covering = _wallet_row(known_at=ts, status="hit", horizon=ts)
    later = _wallet_row(
        known_at=ts + timedelta(days=1), status="hit", horizon=ts + timedelta(days=1)
    )
    assert wallet_covers_trade(covering, trade) is True
    assert wallet_covers_trade(later, trade) is False


@pytest.mark.asyncio
async def test_completed_hit_writes_fill_horizon() -> None:
    ts = stamp()

    async def hit_fetch(path: str, _params: Mapping[str, str]) -> object:
        if path.endswith("/user-stats"):
            return {"data": {"trades": 0, "join_date": None}}
        return {"data": [], "pagination": {"next_cursor": None, "has_more": False}}

    await _assert_walk_horizon(
        fetch_json=hit_fetch, expected_status="hit", trade_ts=ts, page_budget=5
    )


@pytest.mark.asyncio
async def test_completed_partial_writes_fill_horizon() -> None:
    ts = stamp()

    async def partial_fetch(path: str, _params: Mapping[str, str]) -> object:
        if path.endswith("/user-stats"):
            return {"data": {"trades": 2}}
        if path.endswith("/positions"):
            return {"data": [], "pagination": {"next_cursor": None, "has_more": False}}
        return {
            "data": [{"id": "t1", "timestamp": int(ts.timestamp()) - 10, "conditionId": "c1"}],
            "pagination": {"next_cursor": "c1", "has_more": True},
        }

    await _assert_walk_horizon(
        fetch_json=partial_fetch, expected_status="partial", trade_ts=ts, page_budget=2
    )


@pytest.mark.asyncio
async def test_completed_miss_writes_fill_horizon() -> None:
    ts = stamp()

    async def miss_fetch(_path: str, _params: Mapping[str, str]) -> object:
        return {"data": None}

    await _assert_walk_horizon(
        fetch_json=miss_fetch, expected_status="miss", trade_ts=ts, page_budget=5
    )


@pytest.mark.asyncio
async def test_completed_failed_writes_fill_horizon() -> None:
    ts = stamp()

    async def fail_fetch(_path: str, _params: Mapping[str, str]) -> object:
        raise httpx.ConnectError("down")

    await _assert_walk_horizon(
        fetch_json=fail_fetch, expected_status="failed", trade_ts=ts, page_budget=5
    )


@pytest.mark.asyncio
async def test_skipped_budget_walk_does_not_write_horizon() -> None:
    async def unused(_path: str, _params: Mapping[str, str]) -> object:
        raise AssertionError("skipped budget must not fetch")

    result = await walk_lifetime_hydrate(
        proxy_wallet=_WALLET, trade_ts=stamp(), page_budget=0, fetch_json=unused
    )
    assert result.status == "skipped_budget"
    assert result.event_horizon_at is None


@pytest.mark.asyncio
async def test_completed_persist_writes_walked_fill_horizon() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()

    async def fake_walk(_context: ArmContext) -> HydrateWalkResult:
        return HydrateWalkResult(
            status="partial",
            lifetime_is_first_trade=None,
            payload={"source": "data_api_v2", "truncated": True, "trade_count": 4},
            event_horizon_at=None,
            pages_used=2,
        )

    async with factory() as session:
        trade = trade_row(observation_id="obs-persist", trade_ts=ts, wallet=_WALLET)
        session.add(trade)
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_hydrate=fake_walk,
        )
        assert await run_hydrate_arm(context) == "partial"
        row = (
            await session.execute(
                select(ArchiveWalletModel).where(ArchiveWalletModel.proxy_wallet == _WALLET)
            )
        ).scalar_one()
        assert row.event_horizon_at is not None
        assert _utc(row.event_horizon_at) == ts
        assert wallet_covers_trade(row, trade) is True
    await engine.dispose()


@pytest.mark.asyncio
async def test_stub_pending_does_not_cover() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        trade = trade_row(observation_id="obs-stub", trade_ts=ts, wallet=_WALLET)
        session.add(trade)
        session.add(
            _wallet_row(
                known_at=ts,
                status="pending",
                horizon=None,
                payload={"source": "data_api_stub"},
                first_trade=None,
            )
        )
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
        )
        assert await run_hydrate_arm(context) == "pending"
        covering = await wallet_as_of_trade(session, trade)
        assert covering is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_later_null_horizon_partial_does_not_hide_covering_hit() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(observation_id="obs-shadow", trade_ts=ts, wallet=_WALLET)
        trade.wallet_hydrate_status = "hit"
        session.add(trade)
        session.add(_wallet_row(known_at=ts + timedelta(minutes=1), status="hit", horizon=ts))
        session.add(
            _wallet_row(
                known_at=ts + timedelta(hours=2),
                status="partial",
                horizon=None,
                first_trade=None,
            )
        )
        await session.flush()
        covering = await wallet_as_of_trade(session, trade)
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        assert covering is not None
        assert covering.wallet_hydrate_status == "hit"
        assert snapshot.hydrate_status == "hit"
        assert snapshot.wallet is not None
    await engine.dispose()
