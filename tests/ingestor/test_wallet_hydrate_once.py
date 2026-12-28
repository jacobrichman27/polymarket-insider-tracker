"""One lifetime hydrate per wallet and one resumable upgrade."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import (
    HYDRATE_UPGRADE_TRIGGER,
    ArmContext,
    BudgetLedger,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_upgrades import (
    RESUME_KEY,
    UPGRADE_ATTEMPT_KEY,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.shared_arms import load_shared_arm_reuse
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import run_hydrate_arm
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
    decode_resume_state,
    encode_resume_state,
    estimated_walk_pages,
    shared_http_hydrate_fetcher,
    stats_trades_hint,
    walk_lifetime_hydrate,
)
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    EnrichmentWorkItemModel,
    TradeFeaturesModel,
    TradeModel,
)
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row


def _page(rows: list[object], cursor: str | None) -> object:
    return {"data": rows, "pagination": {"next_cursor": cursor, "has_more": cursor is not None}}


class _History:
    """Paged wallet history that records each request."""

    def __init__(self, *, trade_pages: int, closed_pages: int = 1, fills: int = 3_000) -> None:
        self.trade_pages = trade_pages
        self.closed_pages = closed_pages
        self.fills = fills
        self.requests: list[tuple[str, str | None]] = []
        self.fail_with: Exception | None = None

    async def __call__(self, path: str, params: Mapping[str, str]) -> object:
        name = path.rsplit("/", 1)[-1]
        cursor = params.get("cursor")
        self.requests.append((name, cursor))
        if self.fail_with is not None:
            raise self.fail_with
        if name == "user-stats":
            return {"data": {"all_time_pnl": {"trade_count": self.fills}}}
        index = int(cursor or 0)
        if name == "positions":
            return self._closed(index)
        return self._trades(index)

    def _trades(self, index: int) -> object:
        row = {
            "timestamp": int(stamp().timestamp()) - 100 - index,
            "conditionId": f"m{index}",
            "size": 2.0,
            "price": 0.5,
        }
        return _page([row], _next(index, self.trade_pages))

    def _closed(self, index: int) -> object:
        row = {
            "last_event_at": int(stamp().timestamp()) - 50,
            "avg_price": 0.5,
            "realized_pnl": 1.0,
            "size": 2.0,
        }
        return _page([row], _next(index, self.closed_pages))


def _next(index: int, total: int) -> str | None:
    return str(index + 1) if index + 1 < total else None


def _archive(*, pages: int = 3, heavy: int = 40) -> ArchiveSettings:
    return ArchiveSettings(
        ARCHIVE_ENABLED=True,
        ARCHIVE_FEATURING_ENABLED=True,
        ARCHIVE_ENRICHMENT_HYDRATE_PAGES=pages,
        ARCHIVE_ENRICHMENT_HYDRATE_PAGES_HEAVY=heavy,
        ARCHIVE_ENRICHMENT_HYDRATE_SECONDS=45,
        ARCHIVE_ENRICHMENT_HYDRATE_SECONDS_HEAVY=120,
    )


def _context(
    session: AsyncSession,
    trade: TradeModel,
    history: _History,
    *,
    trigger: str = "insert_time",
    archive: ArchiveSettings | None = None,
) -> ArmContext:
    settings = archive or _archive()
    return ArmContext(
        session=session,
        trade=trade,
        archive=settings,
        ledger=BudgetLedger.from_settings(settings),
        fetch_hydrate_json=history,
        work_trigger=trigger,
    )


async def _wallets(session: AsyncSession) -> list[ArchiveWalletModel]:
    result = await session.execute(select(ArchiveWalletModel).order_by(ArchiveWalletModel.known_at))
    return list(result.scalars().all())


async def _work(session: AsyncSession, trigger: str) -> list[EnrichmentWorkItemModel]:
    result = await session.execute(
        select(EnrichmentWorkItemModel).where(EnrichmentWorkItemModel.trigger == trigger)
    )
    return list(result.scalars().all())


def _payload(row: ArchiveWalletModel) -> dict[str, object]:
    mapping = json_object(row.payload)
    assert mapping is not None
    return mapping


def _snapshot(trade: TradeModel, archive: ArchiveSettings) -> TradeFeaturesModel:
    return TradeFeaturesModel(
        observation_id=trade.observation_id,
        trade_ts=trade.trade_ts,
        feature_version=archive.feature_version,
        order_as_of_contract="fully_enriched",
        enrichment_budget_version=archive.enrichment_budget_version,
        fingerprint_version="fp",
        payload={},
        materialized_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_later_fill_reuses_partial_and_upgrade_resumes() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=5)
    archive = _archive()
    async with factory() as session:
        first = trade_row(observation_id="first", trade_ts=stamp())
        later = trade_row(observation_id="later", trade_ts=stamp() + timedelta(minutes=1))
        session.add_all([first, later])
        await session.flush()
        assert await run_hydrate_arm(_context(session, first, history)) == "partial"
        walked = len(history.requests)
        assert await run_hydrate_arm(_context(session, later, history)) == "partial"
        assert len(history.requests) == walked
        assert (await load_shared_arm_reuse(session, later))["hydrate"] == "partial"
        assert "hydrate" not in await load_shared_arm_reuse(session, first, hydrate_upgrade=True)
        assert len(await _work(session, HYDRATE_UPGRADE_TRIGGER)) == 1
        later.wallet_hydrate_status = "partial"
        session.add(_snapshot(later, archive))
        await session.flush()

        upgrade = _context(session, first, history, trigger=HYDRATE_UPGRADE_TRIGGER)
        assert await run_hydrate_arm(upgrade) == "hit"
        assert history.requests[walked] == ("trades", "2")
        rows = await _wallets(session)
        assert RESUME_KEY not in _payload(rows[0])
        assert _payload(rows[-1])["trade_count"] == 5
        assert _payload(rows[-1])["market_count"] == 5
        assert [item.observation_id for item in await _work(session, "retry")] == ["later"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_refresh_reopens_a_finished_retry() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=4)
    archive = _archive()
    async with factory() as session:
        first = trade_row(observation_id="first", trade_ts=stamp())
        later = trade_row(observation_id="later", trade_ts=stamp() + timedelta(minutes=1))
        later.wallet_hydrate_status = "partial"
        session.add_all([first, later])
        await session.flush()
        await run_hydrate_arm(_context(session, first, history))
        session.add(_snapshot(later, archive))
        session.add(
            EnrichmentWorkItemModel(
                observation_id="later",
                trade_ts=later.trade_ts,
                enrichment_budget_version=archive.enrichment_budget_version,
                trigger="retry",
                status="completed",
                enqueued_at=stamp(),
            )
        )
        await session.flush()
        await run_hydrate_arm(_context(session, first, history, trigger=HYDRATE_UPGRADE_TRIGGER))
        assert [item.status for item in await _work(session, "retry")] == ["pending"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_wallet_too_large_for_heavy_cap_stays_partial() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=10, fills=500_000)
    async with factory() as session:
        trade = trade_row(observation_id="big", trade_ts=stamp())
        session.add(trade)
        await session.flush()
        assert await run_hydrate_arm(_context(session, trade, history)) == "partial"
        assert await _work(session, HYDRATE_UPGRADE_TRIGGER) == []
        rows = await _wallets(session)
        assert RESUME_KEY not in _payload(rows[0])
        walked = len(history.requests)
        upgrade = _context(session, trade, history, trigger=HYDRATE_UPGRADE_TRIGGER)
        assert await run_hydrate_arm(upgrade) == "partial"
        assert len(history.requests) == walked
    await engine.dispose()


@pytest.mark.asyncio
async def test_failed_upgrade_keeps_prior_partial() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=5)
    archive = _archive()
    async with factory() as session:
        trade = trade_row(observation_id="keep", trade_ts=stamp())
        session.add(trade)
        await session.flush()
        await run_hydrate_arm(_context(session, trade, history))
        history.fail_with = ValueError("bad page")
        upgrade = _context(session, trade, history, trigger=HYDRATE_UPGRADE_TRIGGER)
        assert await run_hydrate_arm(upgrade) == "partial"
        rows = await _wallets(session)
        assert len(rows) == 1
        payload = _payload(rows[0])
        assert payload["trade_count"] == 2
        assert payload[UPGRADE_ATTEMPT_KEY] == archive.enrichment_budget_version
        assert RESUME_KEY not in payload
        walked = len(history.requests)
        again = _context(session, trade, history, trigger=HYDRATE_UPGRADE_TRIGGER)
        assert await run_hydrate_arm(again) == "partial"
        assert len(history.requests) == walked
    await engine.dispose()


@pytest.mark.asyncio
async def test_upgrade_that_stays_partial_is_marked_attempted() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=100)
    async with factory() as session:
        trade = trade_row(observation_id="still", trade_ts=stamp())
        session.add(trade)
        await session.flush()
        await run_hydrate_arm(_context(session, trade, history))
        upgrade = _context(session, trade, history, trigger=HYDRATE_UPGRADE_TRIGGER)
        assert await run_hydrate_arm(upgrade) == "partial"
        assert len(history.requests) == 40
        assert UPGRADE_ATTEMPT_KEY in _payload((await _wallets(session))[-1])
    await engine.dispose()


@pytest.mark.asyncio
async def test_resume_continues_closed_positions() -> None:
    history = _History(trade_pages=2, closed_pages=4)
    first = await walk_lifetime_hydrate(
        proxy_wallet="0x1", trade_ts=stamp(), page_budget=4, fetch_json=history
    )
    assert first.resume is not None
    state = decode_resume_state(encode_resume_state(first.resume))
    assert state is not None
    resumed = await walk_lifetime_hydrate(
        proxy_wallet="0x1",
        trade_ts=stamp(),
        page_budget=10,
        fetch_json=history,
        resume=state,
        resume_stats={"all_time_pnl": {"trade_count": 3_000}},
    )
    assert resumed.status == "hit"
    assert resumed.payload["market_count"] == 2
    assert resumed.payload["resolved_bets"] == 4
    assert resumed.pages_used == 3


@pytest.mark.asyncio
async def test_walk_stops_between_pages_when_time_runs_out() -> None:
    history = _History(trade_pages=10)
    result = await walk_lifetime_hydrate(
        proxy_wallet="0x1",
        trade_ts=stamp(),
        page_budget=50,
        fetch_json=history,
        expired=lambda: len(history.requests) >= 3,
    )
    assert result.status == "partial"
    assert len(history.requests) == 3


@pytest.mark.asyncio
async def test_arm_enforces_wall_cap_during_walk() -> None:
    engine, factory, _ = await memory_factory()
    history = _History(trade_pages=10)
    async with factory() as session:
        trade = trade_row(observation_id="wall", trade_ts=stamp())
        session.add(trade)
        await session.flush()
        context = _context(session, trade, history)
        context.ledger.started_at = datetime.now(UTC) - timedelta(hours=1)
        assert await run_hydrate_arm(context) == "partial"
        assert history.requests == [("user-stats", None)]
    await engine.dispose()


@pytest.mark.asyncio
async def test_failed_page_is_retried_without_restarting_walk() -> None:
    history = _History(trade_pages=3)
    failures = {"left": 1}

    async def flaky(path: str, params: Mapping[str, str]) -> object:
        if params.get("cursor") == "1" and failures["left"]:
            failures["left"] -= 1
            raise httpx.ConnectError("blip")
        return await history(path, params)

    result = await walk_lifetime_hydrate(
        proxy_wallet="0x1", trade_ts=stamp(), page_budget=10, fetch_json=flaky
    )
    assert result.status == "hit"
    assert [name for name, _ in history.requests].count("user-stats") == 1


@pytest.mark.asyncio
async def test_client_error_status_is_not_retried() -> None:
    calls = {"n": 0}

    async def missing(path: str, _params: Mapping[str, str]) -> object:
        calls["n"] += 1
        request = httpx.Request("GET", path)
        response = httpx.Response(404, request=request)
        raise httpx.HTTPStatusError("missing", request=request, response=response)

    result = await walk_lifetime_hydrate(
        proxy_wallet="0x1", trade_ts=stamp(), page_budget=5, fetch_json=missing
    )
    assert result.status == "failed"
    assert calls["n"] == 1


def test_walk_page_estimate_uses_fill_count_and_closed_pages() -> None:
    assert stats_trades_hint({"trades": 9}) is None
    assert stats_trades_hint({"all_time_pnl": {"trade_count": 9}}) == 9
    payload = {
        "user_stats": {"all_time_pnl": {"trade_count": 10_000}},
        "trade_count": 5_000,
        "market_count": 500,
        "resolved_bets": 0,
    }
    assert estimated_walk_pages(payload) == 1 + 10 + 10
    assert decode_resume_state("not-a-state") is None
    assert decode_resume_state(None) is None


@pytest.mark.asyncio
async def test_shared_fetcher_is_callable() -> None:
    async with shared_http_hydrate_fetcher() as fetch:
        assert callable(fetch)
