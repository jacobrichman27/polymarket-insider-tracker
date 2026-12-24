"""Tape pair-assist for fill counterparties without featuring the other leg."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.receipt_decode import V2_EXCHANGE_TAKERS
from polymarket_insider_tracker.ingestor.archive.shared_arms import apply_tape_pair_assist
from polymarket_insider_tracker.storage.models import TradeModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

_EXCHANGE = next(iter(V2_EXCHANGE_TAKERS))


async def _load(session: AsyncSession, observation_id: str) -> TradeModel:
    row = (
        await session.execute(select(TradeModel).where(TradeModel.observation_id == observation_id))
    ).scalar_one()
    return row


@pytest.mark.asyncio
async def test_unfeatured_opposite_leg_gets_counterparties() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-big",
            trade_ts=ts,
            wallet="0xbig",
            size="20000",
            side="BUY",
        )
        small = trade_row(
            observation_id="obs-small",
            trade_ts=ts,
            wallet="0xsmall",
            size="10",
            price="0.45",
            side="SELL",
        )
        session.add_all([featured, small])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xsmall"]
        assert featured.counterparty_wallets == ["0xsmall"]
        small_row = await _load(session, "obs-small")
        assert small_row.counterparty_wallets == ["0xbig"]
        assert small_row.receipt_status == "not_attempted"
    await engine.dispose()


@pytest.mark.asyncio
async def test_same_token_sibling_maker_is_not_a_counterparty() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-maker",
            trade_ts=ts,
            wallet="0xmaker",
            receipt_status="ok",
            side="BUY",
        )
        featured.counterparty_wallets = ["0xtaker"]
        taker = trade_row(
            observation_id="obs-taker",
            trade_ts=ts,
            wallet="0xtaker",
            size="10",
            side="SELL",
        )
        sibling = trade_row(
            observation_id="obs-sibling",
            trade_ts=ts,
            wallet="0xsibling",
            size="20",
            side="BUY",
        )
        session.add_all([featured, taker, sibling])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xtaker"]
        assert featured.counterparty_wallets == ["0xtaker"]
        sibling_row = await _load(session, "obs-sibling")
        assert sibling_row.counterparty_wallets is None
    await engine.dispose()


@pytest.mark.asyncio
async def test_receipt_counterparties_are_kept_and_tape_adds_opposite_legs() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-taker",
            trade_ts=ts,
            wallet="0xtaker",
            receipt_status="partial",
            side="SELL",
        )
        featured.counterparty_wallets = ["0xmaker-a"]
        maker_a = trade_row(
            observation_id="obs-maker-a",
            trade_ts=ts,
            wallet="0xmaker-a",
            side="BUY",
        )
        maker_b = trade_row(
            observation_id="obs-maker-b",
            trade_ts=ts,
            wallet="0xmaker-b",
            size="30",
            side="BUY",
        )
        sibling = trade_row(
            observation_id="obs-sibling",
            trade_ts=ts,
            wallet="0xsibling",
            size="40",
            side="SELL",
        )
        session.add_all([featured, maker_a, maker_b, sibling])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xmaker-a", "0xmaker-b"]
        assert featured.counterparty_wallets == ["0xmaker-a", "0xmaker-b"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_complementary_token_same_side_is_a_counterparty() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-yes",
            trade_ts=ts,
            wallet="0xyes",
            token_id="tok-yes",
            receipt_status="ok",
            side="BUY",
        )
        featured.counterparty_wallets = ["0xno"]
        opposite = trade_row(
            observation_id="obs-no",
            trade_ts=ts,
            wallet="0xno",
            token_id="tok-no",
            size="10",
            side="BUY",
        )
        session.add_all([featured, opposite])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xno"]
        opposite_row = await _load(session, "obs-no")
        assert opposite_row.counterparty_wallets == ["0xyes"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_failed_decode_does_not_keep_sibling_makers() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-failed",
            trade_ts=ts,
            wallet="0xmaker",
            receipt_status="failed",
            side="BUY",
        )
        featured.counterparty_wallets = ["0xsibling", _EXCHANGE]
        opposite = trade_row(
            observation_id="obs-taker",
            trade_ts=ts,
            wallet="0xtaker",
            size="10",
            side="SELL",
        )
        sibling = trade_row(
            observation_id="obs-sibling",
            trade_ts=ts,
            wallet="0xsibling",
            size="20",
            side="BUY",
        )
        session.add_all([featured, opposite, sibling])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xtaker"]
        assert featured.counterparty_wallets == ["0xtaker"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_exchange_wallet_is_never_stored_as_counterparty() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        featured = trade_row(
            observation_id="obs-taker",
            trade_ts=ts,
            wallet="0xtaker",
            receipt_status="ok",
            side="BUY",
        )
        featured.counterparty_wallets = [_EXCHANGE, "0xmaker"]
        maker = trade_row(
            observation_id="obs-maker",
            trade_ts=ts,
            wallet="0xmaker",
            size="10",
            side="SELL",
        )
        session.add_all([featured, maker])
        await session.flush()
        wallets = await apply_tape_pair_assist(session, featured)
        assert wallets == ["0xmaker"]
        assert _EXCHANGE not in wallets
    await engine.dispose()
