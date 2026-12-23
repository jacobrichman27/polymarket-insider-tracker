"""Receipt arm with injectable fetcher (T059)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import pytest
from eth_abi.abi import encode as abi_encode

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.enrichment_arms import run_receipt_arm
from polymarket_insider_tracker.ingestor.archive.receipt_decode import ORDER_FILLED_TOPIC0
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

_TOKEN = 4242
_WALLET = "0xabc0000000000000000000000000000000000001"
_MAKER = "0xdef0000000000000000000000000000000000002"


def _pad_addr(addr: str) -> str:
    return "0x" + addr.lower().replace("0x", "").rjust(64, "0")


def _buy_receipt() -> dict[str, object]:
    data = abi_encode(
        ["uint256", "uint256", "uint256", "uint256", "uint256"],
        [_TOKEN, 0, 100, 50, 500_000],
    )
    return {
        "blockNumber": 42,
        "logs": [
            {
                "topics": [
                    ORDER_FILLED_TOPIC0,
                    "0x" + "22" * 32,
                    _pad_addr(_MAKER),
                    _pad_addr(_WALLET),
                ],
                "data": "0x" + data.hex(),
                "logIndex": 4,
                "blockNumber": 42,
            }
        ],
    }


@pytest.mark.asyncio
async def test_receipt_arm_ok_with_injected_fetcher() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()

    async def fetch(_tx: str) -> Mapping[str, object]:
        return _buy_receipt()

    async with factory() as session:
        trade = trade_row(
            observation_id="obs-ok",
            trade_ts=ts,
            wallet=_WALLET,
            token_id=str(_TOKEN),
        )
        session.add(trade)
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_receipt=fetch,
        )
        status = await run_receipt_arm(context)
        assert status == "ok"
        assert trade.receipt_status == "ok"
        assert trade.onchain_direction == "buy"
        assert trade.log_index == 4
        assert trade.block_number == 42
        assert trade.fee_usdc == Decimal("0.5")
        assert context.ledger.rpc_used == 1
    await engine.dispose()


@pytest.mark.asyncio
async def test_receipt_arm_failed_when_fetcher_returns_none() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()

    async def fetch(_tx: str) -> None:
        return None

    async with factory() as session:
        trade = trade_row(observation_id="obs-miss", trade_ts=ts)
        trade.onchain_direction = "buy"
        trade.log_index = 11
        trade.maker_wallet = _MAKER
        trade.taker_wallet = _WALLET
        session.add(trade)
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_receipt=fetch,
        )
        assert await run_receipt_arm(context) == "failed"
        assert trade.receipt_status == "failed"
        assert trade.onchain_direction is None
        assert trade.log_index is None
        assert trade.maker_wallet is None
        assert trade.taker_wallet is None
    await engine.dispose()
