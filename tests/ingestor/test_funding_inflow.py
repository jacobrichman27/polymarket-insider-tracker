"""pUSD inflows are split into external deposits and protocol activity."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from eth_typing import HexStr
from web3.exceptions import Web3Exception

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.funding_inflow import (
    PUSD,
    PUSD_ONRAMP,
    PUSD_WRAPPED_TOPIC,
)
from polymarket_insider_tracker.ingestor.archive.funding_log_provider import LogProviderGuard
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    clear_block_timestamp_cache,
    lookup_funding_from_transfers,
)
from polymarket_insider_tracker.ingestor.archive.receipt_decode import ORDER_FILLED_V2_TOPIC0
from polymarket_insider_tracker.profiler._funding_rpc import USDC_BRIDGED, TransferLogScanner
from polymarket_insider_tracker.storage.models import ProxyFundingModel
from tests.fakes import FakeAsyncWeb3, FakeEth, TransferLogIndex, transfer_log
from tests.ingestor.featured_enrichment_harness import memory_factory, trade_row
from tests.profiler.funding_support import TEST_SOURCE, TEST_WALLET

_FILL = datetime(2026, 12, 27, tzinfo=UTC)
_ZERO = "0x" + "0" * 40
_EXCHANGE = "0xe3333700ca9d93003f00f0f71f8515005f6c00aa"
_POSITIONS = "0x006f54f7f9a22e0000cc2ab60031000000ae9fef"
_REWARDS = "0x2c2795ea295d5eb51f9121b728ed2ea4e936a709"
_ROUTER = "0x" + "77" * 20
_RELAY_SOLVER = "0xf70da97812cb96acdf810712aa562db8dfa3dbef"


class _Host:
    def __init__(self, eth: FakeEth) -> None:
        self._w3 = FakeAsyncWeb3(eth)

    async def acquire_rate_limit(self) -> None:
        return None

    def select_web3(self) -> FakeAsyncWeb3:
        return self._w3


class _NoReceiptEth(FakeEth):
    async def get_transaction_receipt(self, transaction_hash: HexStr) -> Mapping[str, object]:
        _ = transaction_hash
        raise Web3Exception("receipt unavailable")


class _EmptyReceiptEth(FakeEth):
    async def get_transaction_receipt(self, transaction_hash: HexStr) -> Mapping[str, object]:
        _ = transaction_hash
        return {"logs": []}


async def _no_sleep(seconds: float) -> None:
    _ = seconds


def _tx(seed: int) -> str:
    return f"0x{seed:064x}"


def _topic(address: str) -> bytes:
    return bytes.fromhex(address.removeprefix("0x").zfill(64))


def _transfer(
    logs: TransferLogIndex,
    sender: str,
    *,
    seed: int,
    block: int = 950,
    to: str = TEST_WALLET,
    token: str = PUSD,
    usdc: int = 100,
) -> None:
    logs.add_transfer(
        token,
        transfer_log(
            from_address=sender,
            to_address=to,
            amount=usdc * 1_000_000,
            tx_hash=_tx(seed),
            block_number=block,
        ),
    )


def _event(
    logs: TransferLogIndex, emitter: str, topics: list[bytes], *, seed: int, block: int = 950
) -> None:
    logs.add_event(
        emitter,
        {
            "topics": topics,
            "data": b"",
            "transactionHash": bytes.fromhex(_tx(seed)[2:]),
            "blockNumber": block,
        },
    )


def _wrap(logs: TransferLogIndex, recipient: str, *, seed: int, source: str = TEST_SOURCE) -> None:
    _transfer(logs, source, seed=seed, to=PUSD, token=USDC_BRIDGED)
    _transfer(logs, _ZERO, seed=seed, to=recipient)
    _wrapped_event(logs, recipient, seed=seed)


def _wrapped_event(logs: TransferLogIndex, recipient: str, *, seed: int) -> None:
    topics = [
        bytes.fromhex(PUSD_WRAPPED_TOPIC[2:]),
        _topic(PUSD_ONRAMP),
        _topic(USDC_BRIDGED),
        _topic(recipient),
    ]
    _event(logs, PUSD, topics, seed=seed)


def _prior(**overrides: Any) -> ProxyFundingModel:
    values: dict[str, Any] = {
        "proxy_wallet": TEST_WALLET,
        "known_at": _FILL,
        "funding_lookup_status": "pending",
        "wallet_created_at": _FILL - timedelta(days=30),
        "payload": {"writer": "transfer_logs_stub"},
    }
    return ProxyFundingModel(**{**values, **overrides})


async def _lookup(
    eth: FakeEth, prior: ProxyFundingModel | None = None, *, fill: int = 1_000
) -> FundingLookupResult:
    clear_block_timestamp_cache()
    engine, factory, _ = await memory_factory()
    archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
    ledger = BudgetLedger(wall_seconds=60, rpc_cap=64, hydrate_pages=1, hydrate_seconds=1)
    lookback = 99 if fill == 1_000 else 20_000
    scanner = TransferLogScanner(
        _Host(eth), chunk_size_blocks=lookback + 1, max_lookback_blocks=lookback
    )
    guard = LogProviderGuard(sleep=_no_sleep)
    try:
        async with factory() as session:
            trade = trade_row(observation_id="o", trade_ts=_FILL, wallet=TEST_WALLET)
            trade.block_number = fill
            session.add(trade)
            session.add(prior or _prior())
            await session.flush()
            context = ArmContext(session=session, trade=trade, archive=archive, ledger=ledger)
            return await lookup_funding_from_transfers(context, scanner=scanner, guard=guard)
    finally:
        await engine.dispose()


async def _scan(logs: TransferLogIndex) -> FundingLookupResult:
    return await _lookup(FakeEth(block_number=5_000, logs=logs))


async def test_onramp_deposit_names_the_usdc_source_as_routed() -> None:
    logs = TransferLogIndex()
    _wrap(logs, TEST_WALLET, seed=1)
    result = await _scan(logs)
    assert result.status == "hit"
    assert result.payload["first_funder"] == TEST_SOURCE
    assert result.payload["first_funding_token"] == "pUSD"
    assert result.payload["funding_route"] == "router_or_deposit"


async def test_wallet_transfer_is_direct() -> None:
    logs = TransferLogIndex()
    _transfer(logs, TEST_SOURCE, seed=1)
    result = await _scan(logs)
    assert result.payload["first_funder"] == TEST_SOURCE
    assert result.payload["funding_route"] == "direct"


async def test_forwarded_wrap_and_known_service_are_routed() -> None:
    forwarded = TransferLogIndex()
    _wrap(forwarded, _ROUTER, seed=1)
    _transfer(forwarded, _ROUTER, seed=1)
    service = TransferLogIndex()
    _transfer(service, _RELAY_SOLVER, seed=2)
    for logs in (forwarded, service):
        assert (await _scan(logs)).payload["funding_route"] == "router_or_deposit"


async def test_protocol_activity_is_not_external() -> None:
    logs = TransferLogIndex()
    _transfer(logs, _REWARDS, seed=1, block=910)
    _transfer(logs, _ZERO, seed=2, block=920)
    _transfer(logs, TEST_SOURCE, seed=3, block=930)
    fill = [bytes.fromhex(ORDER_FILLED_V2_TOPIC0[2:]), b"\x01" * 32, _topic(TEST_WALLET)]
    _event(logs, _EXCHANGE, fill, seed=3, block=930)
    _transfer(logs, TEST_SOURCE, seed=4, block=940)
    _event(logs, _POSITIONS, [b"\x02" * 32], seed=4, block=940)
    for index in range(20):
        _transfer(logs, _ROUTER, seed=5, block=950, to=f"0x{index + 1:040x}")
    _transfer(logs, _ROUTER, seed=5, block=950)
    _transfer(logs, TEST_SOURCE, seed=6, block=960, usdc=0)
    result = await _scan(logs)
    assert result.status == "miss"
    assert result.payload["funding_capital_kind"] == "protocol_only"
    assert result.payload["protocol_inbound_count"] == 5
    assert result.payload["first_protocol_funder"] == _REWARDS
    assert result.payload["last_protocol_funder"] == _ROUTER
    assert [(q.from_block, q.to_block) for q in logs.queries[1:]] == [(920, 920), (930, 950)]


async def test_wrap_without_usdc_source_is_protocol() -> None:
    logs = TransferLogIndex()
    _transfer(logs, _ZERO, seed=1)
    _wrapped_event(logs, TEST_WALLET, seed=1)
    result = await _scan(logs)
    assert result.status == "miss"
    assert result.payload["first_protocol_funder"] == PUSD_ONRAMP


async def test_unreadable_receipt_truncates_the_scan() -> None:
    logs = TransferLogIndex()
    _transfer(logs, TEST_SOURCE, seed=1)
    failed = await _lookup(_NoReceiptEth(block_number=5_000, logs=logs))
    empty = await _lookup(_EmptyReceiptEth(block_number=5_000, logs=logs))
    assert failed.status == "partial"
    assert failed.payload["scan_failure"] == "Web3Exception"
    assert empty.payload["scan_failure"] == "receipt_unreadable"


async def test_curated_first_fund_is_routed_from_its_receipt() -> None:
    logs = TransferLogIndex()
    _wrap(logs, TEST_WALLET, seed=9)
    prior = _prior(
        funding_lookup_status="hit",
        funding_source="dune",
        first_funding_exact=True,
        payload={"writer": "dune", "first_funder": _ZERO, "first_funded_tx_hash": _tx(9)},
    )
    result = await _lookup(FakeEth(block_number=5_000, logs=logs), prior)
    assert result.payload["first_funder"] == _ZERO
    assert result.payload["funding_route"] == "router_or_deposit"


class _FastChainEth(FakeEth):
    """A chain whose blocks arrive every 1.5 seconds up to the fill block."""

    async def get_block(self, block_identifier: int) -> Mapping[str, object]:
        stamp = int(_FILL.timestamp()) - int((100_000 - block_identifier) * 1.5)
        return {"timestamp": stamp, "number": block_identifier}


async def test_stored_creation_time_starts_the_scan_before_creation() -> None:
    logs = TransferLogIndex()
    _transfer(logs, TEST_SOURCE, seed=1, block=90_010)
    prior = _prior(wallet_created_at=_FILL - timedelta(seconds=15_000))
    result = await _lookup(_FastChainEth(block_number=100_000, logs=logs), prior, fill=100_000)
    assert result.payload["creation_in_window"] is True
    assert result.payload["first_funded_block"] == 90_010
    assert result.first_funding_exact is True
