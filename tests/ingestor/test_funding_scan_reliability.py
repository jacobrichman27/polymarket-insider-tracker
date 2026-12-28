"""Funding scans anchored on the fill, budgeted per request, and guarded."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from web3 import AsyncWeb3

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.funding_inflow import PUSD
from polymarket_insider_tracker.ingestor.archive.funding_log_provider import (
    CIRCUIT_OPEN,
    LogChunk,
    LogProviderGuard,
    fetch_collateral_chunk,
    shared_log_provider_guard,
)
from polymarket_insider_tracker.ingestor.archive.funding_logs_endpoint import (
    select_funding_logs_rpc_url,
)
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    clear_block_timestamp_cache,
    funding_scan_hosts,
    lookup_funding_from_transfers,
)
from polymarket_insider_tracker.profiler._funding_rpc import (
    TRANSFER_EVENT_TOPIC,
    USDC_BRIDGED,
    USDC_NATIVE,
    TransferLogScanner,
)
from polymarket_insider_tracker.storage.models import ProxyFundingModel
from tests.fakes import FakeAsyncWeb3, FakeEth, TransferLogIndex
from tests.ingestor.featured_enrichment_harness import memory_factory, trade_row
from tests.profiler.funding_support import TEST_SOURCE, TEST_WALLET, transfer_to

_BLOCK_TS = 1_704_369_600
_FILL = datetime.fromtimestamp(_BLOCK_TS + 1_000, tz=UTC)


class _Host:
    def __init__(self, eth: FakeEth) -> None:
        self._w3 = FakeAsyncWeb3(eth)

    async def acquire_rate_limit(self) -> None:
        return None

    def select_web3(self) -> FakeAsyncWeb3:
        return self._w3


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _guard(clock: _Clock | None = None) -> LogProviderGuard:
    clock = clock or _Clock()
    return LogProviderGuard(clock=clock, sleep=clock.sleep)


async def _lookup(
    eth: FakeEth,
    *,
    block: int | None = 1_000,
    rpc_cap: int = 64,
    guard: LogProviderGuard | None = None,
) -> tuple[FundingLookupResult, BudgetLedger]:
    clear_block_timestamp_cache()
    engine, factory, _ = await memory_factory()
    archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
    ledger = BudgetLedger(wall_seconds=60, rpc_cap=rpc_cap, hydrate_pages=1, hydrate_seconds=1)
    scanner = TransferLogScanner(_Host(eth), chunk_size_blocks=100, max_lookback_blocks=399)
    try:
        async with factory() as session:
            trade = trade_row(observation_id="o", trade_ts=_FILL, wallet=TEST_WALLET)
            trade.block_number = block
            session.add(trade)
            session.add(
                ProxyFundingModel(
                    proxy_wallet=TEST_WALLET,
                    known_at=_FILL,
                    funding_lookup_status="pending",
                    wallet_created_at=_FILL - timedelta(days=30),
                    payload={"writer": "transfer_logs_stub"},
                )
            )
            await session.flush()
            context = ArmContext(session=session, trade=trade, archive=archive, ledger=ledger)
            result = await lookup_funding_from_transfers(
                context, scanner=scanner, guard=guard or _guard()
            )
    finally:
        await engine.dispose()
    return result, ledger


async def test_scan_ends_at_the_fill_and_reads_every_token_at_once() -> None:
    logs = TransferLogIndex()
    result, ledger = await _lookup(FakeEth(block_number=5_000, logs=logs))
    assert result.status == "miss"
    assert [(q.from_block, q.to_block) for q in logs.queries] == [
        (601, 700),
        (701, 800),
        (801, 900),
        (901, 1_000),
    ]
    assert logs.queries[0].addresses == tuple(
        AsyncWeb3.to_checksum_address(token) for token in (USDC_BRIDGED, USDC_NATIVE, PUSD)
    )
    assert ledger.rpc_used == 4
    assert result.payload["covered_to_block"] == 1_000
    assert result.payload["lookback_blocks"] == 399
    assert "scan_failure" not in result.payload


async def test_hit_keeps_first_and_last_deposits_with_clocks() -> None:
    logs = TransferLogIndex()
    first = transfer_to(TEST_WALLET, TEST_SOURCE, block_number=650, seed=1)
    first["blockTimestamp"] = hex(_BLOCK_TS)
    logs.add_transfer(USDC_NATIVE, first)
    logs.add_transfer(USDC_BRIDGED, transfer_to(TEST_WALLET, TEST_SOURCE, block_number=950, seed=2))
    logs.add_transfer(
        USDC_BRIDGED, transfer_to(TEST_WALLET, TEST_SOURCE, block_number=1_200, seed=3)
    )
    result, _ = await _lookup(FakeEth(block_number=5_000, logs=logs))
    assert result.status == "hit"
    assert result.payload["first_funded_block"] == 650
    assert result.payload["last_funded_block"] == 950
    assert result.payload["first_funding_token"] == "native USDC"
    clock = datetime.fromtimestamp(_BLOCK_TS, tz=UTC).isoformat()
    assert result.payload["first_funded_at"] == clock
    assert result.payload["last_deposit_at"] == clock
    assert result.payload["funding_route"] == "direct"
    scans = [q.from_block for q in logs.queries if q.topics[0] == TRANSFER_EVENT_TOPIC]
    assert scans == [601, 901]


async def test_payouts_do_not_end_either_walk() -> None:
    payout = "0x4d97dcd97ec945f40cf65f87097ace5ea0476045"
    logs = TransferLogIndex()
    for seed, (sender, block) in enumerate(
        ((payout, 650), (TEST_SOURCE, 750), (TEST_SOURCE, 850), (payout, 950))
    ):
        logs.add_transfer(
            USDC_BRIDGED, transfer_to(TEST_WALLET, sender, block_number=block, seed=seed)
        )
    result, _ = await _lookup(FakeEth(block_number=5_000, logs=logs))
    assert result.status == "hit"
    assert result.payload["first_funded_block"] == 750
    assert result.payload["last_funded_block"] == 850
    assert result.payload["protocol_inbound_count"] == 2
    assert result.payload["first_funding_token"] == "USDC.e"
    scans = [q.from_block for q in logs.queries if q.topics[0] == TRANSFER_EVENT_TOPIC]
    assert scans == [601, 701, 901, 801]


async def test_spent_budget_truncates_and_names_the_cause() -> None:
    logs = TransferLogIndex()
    result, ledger = await _lookup(FakeEth(block_number=5_000, logs=logs), rpc_cap=2)
    assert result.status == "partial"
    assert result.payload["scan_failure"] == "rpc_budget"
    assert result.payload["exactness_reason"] == "truncated"
    assert ledger.rpc_used == 2


async def test_failed_chunk_is_retried_then_recorded() -> None:
    logs = TransferLogIndex()
    logs.fail_chunk(601, ConnectionError("down"))
    result, ledger = await _lookup(FakeEth(block_number=5_000, logs=logs))
    assert result.status == "partial"
    assert result.payload["scan_failure"] == "ConnectionError"
    assert len(logs.queries) == 3
    assert ledger.rpc_used == 3


async def test_pruned_history_is_recorded() -> None:
    logs = TransferLogIndex()
    logs.fail_chunk(601, RuntimeError("History has been pruned"))
    result, _ = await _lookup(FakeEth(block_number=5_000, logs=logs))
    assert result.payload["pruned"] is True
    assert result.payload["scan_failure"] == "pruned_history"


async def test_unknown_fill_block_is_estimated_from_head() -> None:
    logs = TransferLogIndex()
    late = transfer_to(TEST_WALLET, TEST_SOURCE, block_number=1_890, seed=1)
    late["blockTimestamp"] = _BLOCK_TS + 1_100
    logs.add_transfer(USDC_BRIDGED, late)
    eth = FakeEth(block_number=2_000, block_timestamp=_BLOCK_TS + 1_200, logs=logs)
    result, _ = await _lookup(eth, block=None)
    assert result.payload["covered_to_block"] == 1_900
    assert result.status == "miss"


async def test_unresolved_head_is_recorded() -> None:
    result, _ = await _lookup(FakeEth(always_fail=True), block=None)
    assert result.status == "partial"
    assert result.payload["scan_failure"] == "head_unresolved"


async def test_open_circuit_skips_the_scan() -> None:
    guard = _guard()
    for _ in range(5):
        guard.record_failure()
    eth = FakeEth(block_number=5_000, logs=TransferLogIndex())
    result, ledger = await _lookup(eth, guard=guard)
    assert result.payload["scan_failure"] == CIRCUIT_OPEN
    assert result.wallet_created_at is not None
    assert result.wallet_created_at.replace(tzinfo=UTC) == _FILL - timedelta(days=30)
    assert eth.call_count == 0
    assert ledger.rpc_used == 0


async def _chunk(
    logs: TransferLogIndex, guard: LogProviderGuard, *, at_head: bool = False
) -> LogChunk:
    return await fetch_collateral_chunk(
        _Host(FakeEth(logs=logs)),
        guard,
        wallet=TEST_WALLET,
        tokens=(USDC_BRIDGED,),
        from_block=0,
        to_block=99,
        charge=lambda: True,
        at_head=at_head,
    )


async def test_circuit_opens_after_repeated_failures_and_recovers() -> None:
    clock = _Clock()
    guard = _guard(clock)
    failing = TransferLogIndex()
    failing.fail_chunk(0, RuntimeError("429 Too Many Requests"))
    for _ in range(5):
        assert (await _chunk(failing, guard)).failure == "rate_limited"
    assert guard.is_open()
    assert (await _chunk(failing, guard)).failure == CIRCUIT_OPEN
    clock.now += 61
    assert (await _chunk(TransferLogIndex(), guard)).failure is None
    assert not guard.is_open()


async def test_unindexed_tip_is_retried_shorter() -> None:
    logs = TransferLogIndex()
    logs.fail_chunk(0, RuntimeError("invalid block range"), to_block=99)
    chunk = await _chunk(logs, _guard(), at_head=True)
    assert chunk.failure is None
    assert chunk.covered_to == 91


async def test_requests_are_paced_and_guards_are_shared() -> None:
    clock = _Clock()
    guard = _guard(clock)
    await guard.acquire()
    await guard.acquire()
    assert clock.slept == [0.125]
    assert shared_log_provider_guard("a.invalid") is shared_log_provider_guard("a.invalid")


def test_dedicated_log_provider_wins() -> None:
    dedicated = "https://logs.invalid"
    assert select_funding_logs_rpc_url("https://p.invalid", None, dedicated=dedicated) == dedicated
    logs, creation = funding_scan_hosts(
        "https://p.invalid", None, max_lookback_blocks=10, logs_rpc_url=dedicated
    )
    assert getattr(logs.polygon_client, "provider_label", None) == "logs.invalid"
    assert getattr(creation.polygon_client, "provider_label", None) == "p.invalid"
