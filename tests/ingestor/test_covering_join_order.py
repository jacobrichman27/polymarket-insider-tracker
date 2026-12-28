"""Covering wallet and funding rows chosen for a fill."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.funding_sync import (
    FAILURE_COOLDOWN_SECS,
    SCAN_HORIZON_KEY,
    FundingLookupResult,
    run_funding_arm,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    best_covering_funding,
    closest_covering_wallet,
    funding_covers_fill,
    wallet_as_of_trade,
)
from polymarket_insider_tracker.ingestor.archive.shared_arms import (
    load_shared_arm_reuse,
    refresh_funding_reuse,
)
from polymarket_insider_tracker.storage.models import ArchiveWalletModel, ProxyFundingModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

_TS = stamp()
_WALLET = "0xcover"


def _wallet(
    status: str, *, horizon: timedelta, known: timedelta, current: bool = True
) -> ArchiveWalletModel:
    payload: dict[str, object] = {"source": "data_api_v2", "trade_count": 3}
    if current:
        payload.update(
            {
                "market_count": 1,
                "first_trade_ts": 1_700_000_000,
                "last_trade_ts": 1_700_000_100,
                "lifetime_volume_usdc": 1.0,
                "resolved_bets": 1,
                "realized_pnl_sum": 1.0,
                "cost_basis_sum": 1.0,
                "closed_sort": "timestamp_asc",
            }
        )
    return ArchiveWalletModel(
        proxy_wallet=_WALLET,
        known_at=_TS + known,
        wallet_hydrate_status=status,
        lifetime_is_first_trade=False if status == "hit" else None,
        payload=payload,
        event_horizon_at=_TS - horizon,
    )


def test_closest_covering_hit_wins_over_a_later_write() -> None:
    trade = trade_row(observation_id="o", trade_ts=_TS, wallet=_WALLET)
    close_hit = _wallet("hit", horizon=timedelta(hours=1), known=timedelta(minutes=1))
    old_hit = _wallet("hit", horizon=timedelta(days=3), known=timedelta(minutes=5))
    partial = _wallet("partial", horizon=timedelta(0), known=timedelta(minutes=9))
    assert closest_covering_wallet([partial, old_hit, close_hit], trade) is close_hit


def test_closest_partial_then_latest_write_without_a_hit() -> None:
    trade = trade_row(observation_id="o", trade_ts=_TS, wallet=_WALLET)
    older = _wallet("partial", horizon=timedelta(hours=2), known=timedelta(minutes=9))
    first = _wallet("partial", horizon=timedelta(hours=1), known=timedelta(minutes=1))
    second = _wallet("partial", horizon=timedelta(hours=1), known=timedelta(minutes=2))
    assert closest_covering_wallet([older, second, first], trade) is second


def test_outdated_hit_does_not_hide_a_current_partial() -> None:
    trade = trade_row(observation_id="o", trade_ts=_TS, wallet=_WALLET)
    stale = _wallet("hit", horizon=timedelta(0), known=timedelta(0), current=False)
    partial = _wallet("partial", horizon=timedelta(hours=1), known=timedelta(minutes=1))
    assert closest_covering_wallet([stale, partial], trade) is partial
    assert closest_covering_wallet([stale], trade) is stale


async def test_wallet_as_of_trade_ignores_later_horizons() -> None:
    engine, factory, _ = await memory_factory()
    async with factory() as session:
        trade = trade_row(observation_id="o", trade_ts=_TS, wallet=_WALLET)
        hit = _wallet("hit", horizon=timedelta(hours=1), known=timedelta(minutes=1))
        later = _wallet("hit", horizon=-timedelta(hours=1), known=timedelta(hours=2))
        session.add_all([trade, hit, later])
        await session.flush()
        chosen = await wallet_as_of_trade(session, trade)
    await engine.dispose()
    assert chosen is not None
    assert chosen.event_horizon_at == (_TS - timedelta(hours=1)).replace(tzinfo=None)


def _funding(status: str, **payload: Any) -> ProxyFundingModel:
    return ProxyFundingModel(
        proxy_wallet=_WALLET,
        known_at=payload.pop("known", _TS),
        funding_lookup_status=status,
        wallet_created_at=_TS - timedelta(days=30),
        payload={"writer_schema": "transfer_logs_v4", **payload},
    )


def _covers(row: ProxyFundingModel, block: int | None = 100) -> bool:
    return funding_covers_fill(row, trade_ts=_TS, block_number=block)


def test_deposits_need_proof_that_they_stop_at_the_fill() -> None:
    before = (_TS - timedelta(hours=1)).isoformat()
    after = (_TS + timedelta(hours=1)).isoformat()
    assert _covers(_funding("hit", first_funder="0xf")) is False
    assert _covers(_funding("hit", last_funded_block=90)) is True
    assert _covers(_funding("hit", last_funded_block=90), block=None) is False
    assert _covers(_funding("hit", first_funded_at=before, last_funded_block=90), None) is False
    assert _covers(_funding("hit", last_deposit_at=before), block=None) is True
    assert _covers(_funding("hit", last_deposit_at=after)) is False
    assert _covers(_funding("hit", last_funded_block=101)) is False
    assert _covers(_funding("hit", first_funded_at=before)) is True
    assert _covers(_funding("hit", first_funded_at=after, last_deposit_at=before)) is False
    assert _covers(_funding("partial", first_funder="0xf", last_funded_block=50)) is True


def test_empty_scans_cover_only_after_their_horizon() -> None:
    horizon: dict[str, Any] = {SCAN_HORIZON_KEY: (_TS - timedelta(hours=1)).isoformat()}
    assert _covers(_funding("miss")) is False
    assert _covers(_funding("miss", **horizon)) is True
    assert (
        _covers(_funding("miss", **{SCAN_HORIZON_KEY: (_TS + timedelta(1)).isoformat()})) is False
    )
    assert _covers(_funding("partial", truncated=True, **horizon)) is False
    assert _covers(_funding("pending", **horizon)) is False
    assert _covers(_funding("miss", truncated=True, **horizon)) is False
    assert _covers(_funding("miss", last_protocol_funded_block=200, **horizon)) is False
    assert _covers(ProxyFundingModel(funding_lookup_status="miss", payload=None)) is False


def test_empty_scan_expires_once_its_lookback_no_longer_overlaps() -> None:
    horizon: dict[str, Any] = {SCAN_HORIZON_KEY: (_TS - timedelta(hours=1)).isoformat()}
    row = _funding("miss", covered_to_block=10, lookback_blocks=50, **horizon)
    assert _covers(row, block=40) is True
    assert _covers(row, block=100) is False
    assert _covers(row, block=None) is False


def test_later_empty_scan_does_not_replace_a_hit() -> None:
    hit = _funding("hit", last_funded_block=50)
    miss = _funding("miss", known=_TS + timedelta(hours=1), **{SCAN_HORIZON_KEY: _TS.isoformat()})
    assert best_covering_funding([miss, hit], trade_ts=_TS, block_number=100) is hit
    assert best_covering_funding([miss], trade_ts=_TS, block_number=100) is miss


def test_protocol_and_outdated_hits_rank_below_a_current_miss() -> None:
    miss = _funding("miss", **{SCAN_HORIZON_KEY: _TS.isoformat()})
    protocol = _funding(
        "hit", first_funder="0xe111180000d2663c0091e4f400237545b87b996b", last_funded_block=5
    )
    outdated = _funding("hit", last_funded_block=5, writer_schema="transfer_logs_v2")
    chosen = best_covering_funding([protocol, outdated, miss], trade_ts=_TS, block_number=100)
    assert chosen is miss


class _Runner:
    def __init__(self, status: str, **payload: object) -> None:
        self.calls = 0
        self._status = status
        self._payload = payload

    async def __call__(self, _context: ArmContext) -> FundingLookupResult:
        self.calls += 1
        return FundingLookupResult(
            status=self._status,
            funding_source="transfer_logs",
            first_funding_exact=None,
            payload={"writer_schema": "transfer_logs_v4", **self._payload},
            wallet_created_at=_TS - timedelta(days=30),
        )


async def _run_twice(runner: _Runner, *rows: ProxyFundingModel) -> list[str]:
    engine, factory, _ = await memory_factory()
    archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
    statuses: list[str] = []
    try:
        async with factory() as session:
            session.add_all(rows)
            for index in range(2):
                trade = trade_row(
                    observation_id=f"o{index}",
                    trade_ts=_TS + timedelta(minutes=index),
                    wallet=_WALLET,
                )
                trade.block_number = 100 + index
                session.add(trade)
                await session.flush()
                context = ArmContext(
                    session=session,
                    trade=trade,
                    archive=archive,
                    ledger=BudgetLedger.from_settings(archive),
                    fetch_funding=runner,
                )
                statuses.append(await run_funding_arm(context))
    finally:
        await engine.dispose()
    return statuses


async def test_failed_scan_waits_out_a_cooldown() -> None:
    runner = _Runner("partial", truncated=True, scan_failure="ConnectError")
    assert await _run_twice(runner) == ["partial", "partial"]
    assert runner.calls == 1


async def test_expired_cooldown_scans_again() -> None:
    old = datetime.now(UTC) - timedelta(seconds=FAILURE_COOLDOWN_SECS + 60)
    runner = _Runner("miss")
    assert await _run_twice(runner, _funding("partial", known=old, truncated=True)) == [
        "miss",
        "miss",
    ]
    assert runner.calls == 1


async def test_failed_rescan_keeps_the_covering_hit() -> None:
    hit = _funding("hit", known=_TS - timedelta(days=2), last_funded_block=50)
    hit.wallet_created_at = None
    runner = _Runner("partial", truncated=True)
    assert await _run_twice(runner, hit) == ["hit", "hit"]
    assert runner.calls == 1


async def test_unresolved_creation_waits_out_a_cooldown() -> None:
    miss = _funding("miss", known=datetime.now(UTC), **{SCAN_HORIZON_KEY: _TS.isoformat()})
    miss.wallet_created_at = None
    runner = _Runner("miss")
    assert await _run_twice(runner, miss) == ["miss", "miss"]
    assert runner.calls == 0


async def test_funding_reuse_is_recomputed_once_the_fill_block_is_known() -> None:
    engine, factory, _ = await memory_factory()
    now = datetime.now(UTC)
    try:
        async with factory() as session:
            trade = trade_row(observation_id="o", trade_ts=_TS, wallet=_WALLET)
            horizon: dict[str, Any] = {SCAN_HORIZON_KEY: _TS.isoformat()}
            session.add_all(
                [
                    trade,
                    _funding("hit", known=now - timedelta(minutes=1), last_funded_block=50),
                    _funding("miss", known=now, **horizon),
                ]
            )
            await session.flush()
            reuse = await load_shared_arm_reuse(session, trade)
            before = reuse.get("funding")
            trade.block_number = 100
            await refresh_funding_reuse(session, trade, reuse)
    finally:
        await engine.dispose()
    assert before == "miss"
    assert reuse["funding"] == "hit"
