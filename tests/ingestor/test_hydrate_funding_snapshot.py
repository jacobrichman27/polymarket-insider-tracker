"""Core and Useful must share one hydrate/funding snapshot per order-as-of contract."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from polymarket_insider_tracker.ingestor.archive.core_bias import EXPLAINED_WALLET_HYDRATE_PENDING
from polymarket_insider_tracker.ingestor.archive.core_snapshot_build import (
    build_core_producer_result,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    FULLY_ENRICHED,
    LIVE_AS_OF,
    load_hydrate_funding_snapshot,
)
from polymarket_insider_tracker.ingestor.archive.useful_snapshot_build import (
    build_useful_producer_result_for_trade,
)
from polymarket_insider_tracker.ingestor.archive.wallet_funding_core import (
    WalletFundingCoreInputs,
    produce_wallet_funding_core,
)
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    ProxyFundingModel,
    TradeModel,
)
from tests.ingestor.featured_enrichment_harness import market_row, memory_factory, stamp, trade_row

_WALLET = "0xabc0000000000000000000000000000000000001"


def _hit_payload() -> dict[str, object]:
    return {
        "source": "data_api_v2",
        "trade_count": 3,
        "market_count": 1,
        "first_trade_ts": 1_700_000_000,
        "last_trade_ts": 1_700_000_100,
        "lifetime_volume_usdc": 500.0,
        "resolved_bets": 10,
        "wins": 8,
        "expected_wins": 4.0,
        "realized_pnl_sum": 10.0,
        "cost_basis_sum": 100.0,
        "closed_sort": "timestamp_asc",
        "truncated": False,
    }


def test_pending_status_echo_is_not_ok() -> None:
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="not_attempted",
            funding_lookup_status="not_attempted",
            archive_start_at=None,
        )
    )
    assert result.values["wallet_hydrate_status"] == "not_attempted"
    assert result.field_status["wallet_hydrate_status"] == EXPLAINED_WALLET_HYDRATE_PENDING
    assert result.field_status["funding_lookup_status"] != "ok"


@pytest.mark.asyncio
async def test_live_as_of_ignores_later_hydrate_hit() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-live",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        session.add(trade)
        session.add(
            ArchiveWalletModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(minutes=5),
                wallet_hydrate_status="hit",
                lifetime_is_first_trade=False,
                payload=_hit_payload(),
                event_horizon_at=ts,
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=LIVE_AS_OF
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=LIVE_AS_OF)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=LIVE_AS_OF
        )
        loaded = (
            await session.execute(select(TradeModel).where(TradeModel.observation_id == "obs-live"))
        ).scalar_one()
        assert snapshot.hydrate_status == "not_attempted"
        assert snapshot.wallet is None
        assert core.values["wallet_hydrate_status"] == "not_attempted"
        assert useful.values["lifetime_skill_pvalue"] is None
        assert useful.field_status["lifetime_skill_pvalue"] == "gated_hydrate"
        assert loaded.wallet_hydrate_status == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_core_and_useful_share_hit_snapshot() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-fe",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.wallet_hydrate_status = "hit"
        trade.funding_lookup_status = "miss"
        session.add(trade)
        session.add(
            ArchiveWalletModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(minutes=5),
                wallet_hydrate_status="hit",
                lifetime_is_first_trade=False,
                payload=_hit_payload(),
                event_horizon_at=ts,
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        loaded = (
            await session.execute(select(TradeModel).where(TradeModel.observation_id == "obs-fe"))
        ).scalar_one()
        assert snapshot.hydrate_status == "hit"
        assert core.values["wallet_hydrate_status"] == "hit"
        assert useful.field_status["lifetime_skill_pvalue"] == "ok"
        assert useful.values["lifetime_skill_pvalue"] is not None
        assert loaded.wallet_hydrate_status == "hit"
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_does_not_leak_later_hit_onto_partial_trade() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-partial",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.wallet_hydrate_status = "partial"
        session.add(trade)
        session.add(
            ArchiveWalletModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(minutes=5),
                wallet_hydrate_status="hit",
                lifetime_is_first_trade=False,
                payload=_hit_payload(),
                event_horizon_at=ts,
            )
        )
        await session.flush()
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        loaded = (
            await session.execute(
                select(TradeModel).where(TradeModel.observation_id == "obs-partial")
            )
        ).scalar_one()
        assert core.values["wallet_hydrate_status"] == "partial"
        assert useful.values["lifetime_skill_pvalue"] is None
        assert useful.field_status["lifetime_skill_pvalue"] == "gated_hydrate"
        assert loaded.wallet_hydrate_status == "partial"
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_skips_later_horizon_wallet() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-horizon",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.wallet_hydrate_status = "hit"
        session.add(trade)
        session.add(
            ArchiveWalletModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(minutes=1),
                wallet_hydrate_status="hit",
                lifetime_is_first_trade=False,
                payload=_hit_payload(),
                event_horizon_at=ts,
            )
        )
        later = _hit_payload()
        later["trade_count"] = 99
        later["last_trade_ts"] = int((ts + timedelta(days=1)).timestamp())
        session.add(
            ArchiveWalletModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(days=1, minutes=5),
                wallet_hydrate_status="hit",
                lifetime_is_first_trade=False,
                payload=later,
                event_horizon_at=ts + timedelta(days=1),
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        assert snapshot.wallet is not None
        assert core.values["lifetime_trades"] == 3
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_skips_later_funding_deposit() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-fund",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "hit"
        trade.block_number = 100
        session.add(trade)
        session.add(
            ProxyFundingModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(minutes=1),
                funding_lookup_status="hit",
                funding_source="transfer_logs",
                first_funding_exact=False,
                payload={
                    "writer": "transfer_logs",
                    "writer_schema": "transfer_logs_v2",
                    "first_funder": "0xfunder",
                    "first_funded_at": (ts - timedelta(days=2)).isoformat(),
                    "last_deposit_at": (ts - timedelta(hours=1)).isoformat(),
                    "last_funded_block": 90,
                },
            )
        )
        session.add(
            ProxyFundingModel(
                proxy_wallet=_WALLET,
                known_at=ts + timedelta(days=2),
                funding_lookup_status="hit",
                funding_source="transfer_logs",
                first_funding_exact=False,
                payload={
                    "writer": "transfer_logs",
                    "writer_schema": "transfer_logs_v2",
                    "first_funder": "0xfunder",
                    "first_funded_at": (ts - timedelta(days=2)).isoformat(),
                    "last_deposit_at": (ts + timedelta(days=1)).isoformat(),
                    "last_funded_block": 200,
                },
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        assert snapshot.funding is not None
        assert core.values["last_deposit_at"] == (ts - timedelta(hours=1)).isoformat()
    await engine.dispose()


def _identity_funding_row(
    *,
    known_at: object,
    status: str,
    schema: str,
    owner: str | None = "0xowner",
    wallet_type: str = "safe",
    last_deposit_at: object | None = None,
    first_funder: str = "0xfunder",
) -> ProxyFundingModel:
    payload: dict[str, object] = {
        "writer": "transfer_logs",
        "writer_schema": schema,
        "inbound_count": 0,
    }
    if last_deposit_at is not None:
        payload["last_deposit_at"] = last_deposit_at
        payload["first_funder"] = first_funder
        payload["first_funded_at"] = last_deposit_at
    return ProxyFundingModel(
        proxy_wallet=_WALLET,
        known_at=known_at,
        funding_lookup_status=status,
        funding_source="transfer_logs",
        owner_address=owner,
        wallet_type=wallet_type,
        first_funding_exact=False,
        payload=payload,
    )


@pytest.mark.asyncio
async def test_fully_enriched_attaches_owner_when_miss_schema_is_stale() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-owner-v2",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "miss"
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(days=2),
                status="miss",
                schema="transfer_logs_v2",
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        assert snapshot.funding is None
        assert snapshot.identity is not None
        assert core.values["owner_address"] == "0xowner"
        assert core.values["wallet_type"] == "safe"
        assert useful.values["same_owner_signer"] == "0xowner"
        assert core.values["first_funder"] is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_attaches_owner_when_trade_funding_not_attempted() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-owner-pending",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "not_attempted"
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(hours=1),
                status="miss",
                schema="transfer_logs_v3",
            )
        )
        await session.flush()
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        assert core.values["owner_address"] == "0xowner"
        assert useful.values["same_owner_signer"] == "0xowner"
        assert core.values["funding_lookup_status"] == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_attaches_owner_when_dune_upgrades_miss_to_hit() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-owner-hit",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "miss"
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(days=1),
                status="hit",
                schema="transfer_logs_v3",
                last_deposit_at=(ts - timedelta(days=3)).isoformat(),
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        assert snapshot.funding is None
        assert core.values["owner_address"] == "0xowner"
        assert core.values["first_funder"] is None
        assert core.values["funding_lookup_status"] == "miss"
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_attaches_later_owner_without_later_deposit_payload() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-owner-later",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "hit"
        trade.block_number = 100
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(minutes=1),
                status="hit",
                schema="transfer_logs_v3",
                owner="0xearly",
                last_deposit_at=(ts - timedelta(hours=1)).isoformat(),
            )
        )
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(days=2),
                status="hit",
                schema="transfer_logs_v3",
                owner="0xlater",
                last_deposit_at=(ts + timedelta(days=1)).isoformat(),
                first_funder="0xlaterfunder",
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        assert snapshot.identity is not None
        assert snapshot.identity.owner_address == "0xlater"
        assert core.values["owner_address"] == "0xlater"
        assert useful.values["same_owner_signer"] == "0xlater"
        assert core.values["first_funder"] == "0xfunder"
        assert core.values["last_deposit_at"] == (ts - timedelta(hours=1)).isoformat()
    await engine.dispose()


@pytest.mark.asyncio
async def test_fully_enriched_attaches_later_owner_when_no_covering_row() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-owner-uncovered",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        trade.funding_lookup_status = "hit"
        trade.block_number = 100
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(days=2),
                status="hit",
                schema="transfer_logs_v3",
                owner="0xlater",
                last_deposit_at=(ts + timedelta(days=1)).isoformat(),
                first_funder="0xlaterfunder",
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=FULLY_ENRICHED)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=FULLY_ENRICHED
        )
        assert snapshot.funding is None
        assert snapshot.identity is not None
        assert core.values["owner_address"] == "0xlater"
        assert useful.values["same_owner_signer"] == "0xlater"
        assert core.values["first_funder"] is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_live_as_of_ignores_later_owner() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(market_row(condition_id="cond-1", known_at=ts - timedelta(hours=1)))
        trade = trade_row(
            observation_id="obs-live-owner",
            trade_ts=ts,
            wallet=_WALLET,
            token_id="tok-1",
        )
        session.add(trade)
        session.add(
            _identity_funding_row(
                known_at=ts + timedelta(minutes=5),
                status="miss",
                schema="transfer_logs_v3",
            )
        )
        await session.flush()
        snapshot = await load_hydrate_funding_snapshot(
            session, trade, order_as_of_contract=LIVE_AS_OF
        )
        core = await build_core_producer_result(session, trade, order_as_of_contract=LIVE_AS_OF)
        useful = await build_useful_producer_result_for_trade(
            session, trade, order_as_of_contract=LIVE_AS_OF
        )
        assert snapshot.identity is None
        assert core.values["owner_address"] is None
        assert useful.values["same_owner_signer"] is None
    await engine.dispose()
