"""Transfer-log funding result mapping and genesis exactness."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from eth_typing import ChecksumAddress
from web3 import AsyncWeb3

from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    FUNDING_TOKEN_NATIVE_USDC,
    FUNDING_TOKEN_USDC_E,
    POLYMARKET_PROTOCOL_CONTRACTS,
    WRITER_SCHEMA,
    CreationCodeScanner,
    InboundTransfer,
    attach_block_times,
    funding_scan_hosts,
    funding_token_label,
    install_polygon_poa_middleware,
    timestamp_seconds,
    transfers_to_funding_result,
)
from polymarket_insider_tracker.profiler._funding_rpc import (
    USDC_BRIDGED,
    USDC_NATIVE,
    TransferLogScanner,
)
from tests.fakes import FakeAsyncWeb3, FakeEth
from tests.profiler.funding_support import TEST_WALLET


def test_creation_search_stays_on_primary_when_logs_move() -> None:
    primary = "https://polygon-mainnet.g.alchemy.com/v2/test-key"
    fallback = "https://polygon-bor.publicnode.com"

    logs, creation = funding_scan_hosts(primary, fallback, max_lookback_blocks=1_000)

    assert _host_label(logs) == "polygon-bor.publicnode.com"
    assert _host_label(creation) == "polygon-mainnet.g.alchemy.com"
    assert logs is not creation


def test_creation_search_shares_the_log_host_on_one_endpoint() -> None:
    primary = "https://polygon-bor.publicnode.com"

    logs, creation = funding_scan_hosts(primary, None, max_lookback_blocks=1_000)

    assert logs is creation
    assert _host_label(logs) == "polygon-bor.publicnode.com"


def _host_label(scanner: TransferLogScanner) -> object:
    return getattr(scanner.polygon_client, "provider_label", None)


class _RecordingEth(FakeEth):
    """``FakeEth`` that records ``eth_getCode`` for one creation host."""

    def __init__(self) -> None:
        super().__init__()
        self.methods: list[str] = []

    async def get_code(self, account: ChecksumAddress, block_identifier: int) -> bytes:
        self.methods.append(f"get_code:{account}:{block_identifier}")
        return b"\x60"


class _RecordingHost:
    """Transfer-log host wrapping one recording ``FakeEth``."""

    def __init__(self) -> None:
        self.eth = _RecordingEth()
        self._w3 = FakeAsyncWeb3(self.eth)

    async def acquire_rate_limit(self) -> None:
        return None

    def select_web3(self) -> FakeAsyncWeb3:
        return self._w3


async def test_code_search_uses_the_creation_host() -> None:
    creation = _RecordingHost()
    untouched = _RecordingHost()
    scanner = CreationCodeScanner(TransferLogScanner(creation))

    assert await scanner.has_code(TEST_WALLET, 50) is True

    checksum = AsyncWeb3.to_checksum_address(TEST_WALLET)
    assert creation.eth.methods == [f"get_code:{checksum}:50"]
    assert untouched.eth.methods == []


def test_null_creation_without_a_settled_reason_is_not_reused() -> None:
    from polymarket_insider_tracker.ingestor.archive.funding_sync import (
        funding_dim_blocks_reuse,
    )
    from polymarket_insider_tracker.storage.models import ProxyFundingModel

    unfinished = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=None,
        payload={"writer_schema": "transfer_logs_v4", "truncated": False},
    )
    assert funding_dim_blocks_reuse(unfinished, can_upgrade=True) is True
    settled = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=None,
        payload={"writer_schema": "transfer_logs_v4", "creation_reason": "no_code_at_head"},
    )
    assert funding_dim_blocks_reuse(settled, can_upgrade=True) is False
    assert funding_dim_blocks_reuse(unfinished, can_upgrade=False) is False


async def test_creation_only_rescan_defers_when_insert_time_backlog_deep() -> None:
    from datetime import UTC, datetime

    from polymarket_insider_tracker.config import ArchiveSettings
    from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
    from polymarket_insider_tracker.ingestor.archive.funding_sync import run_funding_arm
    from polymarket_insider_tracker.storage.models import ProxyFundingModel
    from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository
    from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

    engine, factory, _ = await memory_factory()
    ts = stamp()
    calls = {"n": 0}

    async def fetch_funding(_context: ArmContext) -> FundingLookupResult:
        calls["n"] += 1
        raise AssertionError("creation-only rescan must defer under backlog")

    async with factory() as session:
        trade = trade_row(observation_id="obs-defer-fund", trade_ts=ts, wallet="0xdeferfund")
        session.add(trade)
        session.add(
            ProxyFundingModel(
                proxy_wallet="0xdeferfund",
                known_at=datetime(2026, 12, 1, tzinfo=UTC),
                funding_lookup_status="miss",
                wallet_created_at=None,
                payload={
                    "writer_schema": "transfer_logs_v4",
                    "truncated": False,
                    "scan_horizon_at": ts.isoformat(),
                },
            )
        )
        repo = FeaturingEnrichmentRepository(session)
        for i in range(3):
            other_ts = datetime(2026, 12, 2, i, tzinfo=UTC)
            session.add(
                trade_row(observation_id=f"obs-pf-{i}", trade_ts=other_ts, wallet=f"0xpf{i}")
            )
            await repo.enqueue_work(
                observation_id=f"obs-pf-{i}",
                trade_ts=other_ts,
                enrichment_budget_version="b.v2",
                trigger="insert_time",
                enqueued_at=other_ts,
            )
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_funding=fetch_funding,
        )
        status = await run_funding_arm(context)
        assert status == "miss"
        assert calls["n"] == 0
    await engine.dispose()


def test_transfers_hit_lookback_not_exact() -> None:
    rows = [
        InboundTransfer("0xf1", Decimal("10"), 100, "0xa", USDC_BRIDGED),
        InboundTransfer("0xf2", Decimal("5"), 200, "0xb", USDC_BRIDGED),
    ]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "hit"
    assert result.funding_source == "transfer_logs"
    assert result.first_funding_exact is False
    assert result.first_funder == "0xf1"
    assert result.last_funder == "0xf2"
    assert result.payload["first_funded_tx_hash"] == "0xa"
    assert result.payload["first_funding_usdc"] == "10"
    assert result.payload["first_funding_token"] == FUNDING_TOKEN_USDC_E
    assert result.payload["writer_schema"] == WRITER_SCHEMA
    assert result.payload["exactness_reason"] == "missing_wallet_created_at"
    assert result.payload["creation_in_window"] is False
    assert result.payload["last_funded_block"] == 200


def test_empty_miss_vs_partial() -> None:
    miss = transfers_to_funding_result([], truncated=False)
    assert miss.status == "miss"
    assert miss.first_funding_exact is None
    partial = transfers_to_funding_result([], truncated=True)
    assert partial.status == "partial"
    assert partial.first_funding_exact is False
    assert partial.payload["exactness_reason"] == "truncated"


def test_genesis_backed_complete_walk_is_exact() -> None:
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa", USDC_BRIDGED)]
    result = transfers_to_funding_result(
        rows,
        truncated=False,
        pruned=False,
        genesis_bound="2026-12-01T00:00:00+00:00",
        creation_block=400,
        covered_from_block=400,
        creation_in_window=True,
        exactness_reason="genesis_candidate",
    )
    assert result.status == "hit"
    assert result.first_funding_exact is True
    assert result.payload["exactness_reason"] == "genesis_empty_prefix"
    assert result.payload["creation_in_window"] is True
    assert result.payload["first_funding_token"] == FUNDING_TOKEN_USDC_E


def test_creation_outside_lookback_not_exact() -> None:
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa", USDC_BRIDGED)]
    result = transfers_to_funding_result(
        rows,
        truncated=False,
        genesis_bound="2020-01-01T00:00:00+00:00",
        creation_block=1,
        covered_from_block=1000,
        creation_in_window=False,
        exactness_reason="creation_outside_lookback",
    )
    assert result.first_funding_exact is False
    assert result.payload["exactness_reason"] == "creation_outside_lookback"


def test_pruned_history_not_exact() -> None:
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa", USDC_BRIDGED)]
    result = transfers_to_funding_result(
        rows,
        truncated=False,
        pruned=True,
        genesis_bound="2026-12-01T00:00:00+00:00",
        creation_block=400,
        covered_from_block=400,
        creation_in_window=True,
    )
    assert result.status == "partial"
    assert result.first_funding_exact is False
    assert result.payload["exactness_reason"] == "pruned_history"


def test_truncated_budget_not_exact() -> None:
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa", USDC_BRIDGED)]
    result = transfers_to_funding_result(
        rows,
        truncated=True,
        genesis_bound="2026-12-01T00:00:00+00:00",
        creation_block=400,
        creation_in_window=True,
    )
    assert result.first_funding_exact is False
    assert result.payload["exactness_reason"] == "truncated"


def test_polygon_poa_middleware_is_installed() -> None:
    w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider("http://127.0.0.1:9"))
    before = len(w3.middleware_onion.middleware)
    install_polygon_poa_middleware(w3)
    assert len(w3.middleware_onion.middleware) == before + 1


def test_timestamp_seconds_accepts_int_like_values() -> None:
    assert timestamp_seconds({"timestamp": 1_700_000_000}) == 1_700_000_000
    assert timestamp_seconds({"timestamp": "1700000000"}) == 1_700_000_000
    assert timestamp_seconds({"timestamp": None}) is None
    assert timestamp_seconds({"timestamp": True}) is None


def test_attach_block_times_writes_iso_clocks_from_get_block() -> None:
    asyncio.run(_assert_attach_writes_clocks())


async def _assert_attach_writes_clocks() -> None:
    from polymarket_insider_tracker.ingestor.archive import funding_transfer as ft

    ft.clear_block_timestamp_cache()
    scanner = _FakeTimestampScanner()
    ledger = BudgetLedger(wall_seconds=60, rpc_cap=8, hydrate_pages=10, hydrate_seconds=15)
    payload: dict[str, object] = {"first_funded_block": 100, "last_funded_block": 200}
    await attach_block_times(payload, scanner=scanner, ledger=ledger)
    assert payload["first_funded_at"] == "2023-11-14T22:13:20+00:00"
    assert payload["last_deposit_at"] == "2023-11-14T22:30:00+00:00"
    assert ledger.rpc_used == 2
    again: dict[str, object] = {"first_funded_block": 100, "last_funded_block": 200}
    await attach_block_times(again, scanner=scanner, ledger=ledger)
    assert again["first_funded_at"] == payload["first_funded_at"]
    assert ledger.rpc_used == 2


class _FakeEth:
    async def get_block(self, block_identifier: int) -> dict[str, object]:
        return {"timestamp": 1_700_000_000 + (block_identifier - 100) * 10}


class _FakeWeb3:
    def __init__(self) -> None:
        self._eth = _FakeEth()

    @property
    def eth(self) -> _FakeEth:
        return self._eth


class _FakeHost:
    def select_web3(self) -> _FakeWeb3:
        return _FakeWeb3()


class _FakeTimestampScanner:
    @property
    def polygon_client(self) -> _FakeHost:
        return _FakeHost()


def test_funding_dim_blocks_reuse_partial_scan_incomplete() -> None:
    from datetime import UTC, datetime

    from polymarket_insider_tracker.ingestor.archive.funding_sync import (
        funding_dim_blocks_reuse,
        funding_payload_scan_incomplete,
    )
    from polymarket_insider_tracker.storage.models import ProxyFundingModel

    assert funding_payload_scan_incomplete({"truncated": True}) is True
    assert funding_payload_scan_incomplete({"pruned": True}) is True
    row = ProxyFundingModel(
        proxy_wallet="0x1",
        funding_lookup_status="partial",
        wallet_created_at=datetime.now(UTC),
        payload={"writer_schema": "transfer_logs_v2", "truncated": True},
    )
    assert funding_dim_blocks_reuse(row, can_upgrade=True) is True
    row.funding_lookup_status = "hit"
    assert funding_dim_blocks_reuse(row, can_upgrade=True) is False


def test_young_miss_rescan_respects_cooldown() -> None:
    from datetime import UTC, datetime, timedelta

    from polymarket_insider_tracker.ingestor.archive.funding_sync import (
        funding_dim_blocks_reuse,
    )
    from polymarket_insider_tracker.storage.models import ProxyFundingModel

    now = datetime.now(UTC)
    fresh = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=now - timedelta(days=1),
        known_at=now - timedelta(minutes=5),
        payload={"writer_schema": "transfer_logs_v4"},
    )
    assert funding_dim_blocks_reuse(fresh, can_upgrade=True) is False
    cooled = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=now - timedelta(days=1),
        known_at=now - timedelta(minutes=31),
        payload={"writer_schema": "transfer_logs_v4"},
    )
    assert funding_dim_blocks_reuse(cooled, can_upgrade=True) is True
    recent_old_wallet = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=now - timedelta(days=8),
        known_at=now - timedelta(hours=2),
        payload={"writer_schema": "transfer_logs_v4"},
    )
    assert funding_dim_blocks_reuse(recent_old_wallet, can_upgrade=True) is False
    stale_old_wallet = ProxyFundingModel(
        proxy_wallet="0xabc",
        funding_lookup_status="miss",
        wallet_created_at=now - timedelta(days=8),
        known_at=now - timedelta(hours=25),
        payload={"writer_schema": "transfer_logs_v4"},
    )
    assert funding_dim_blocks_reuse(stale_old_wallet, can_upgrade=True) is True


def test_transfers_to_funding_result_strips_protocol_funders() -> None:
    protocol = next(iter(POLYMARKET_PROTOCOL_CONTRACTS))
    rows = [
        InboundTransfer(
            funder=protocol,
            amount_usdc=Decimal("1"),
            block_number=1,
            tx_hash="0xa",
            token=USDC_BRIDGED,
        ),
        InboundTransfer(
            funder="0x1184d0edb04ad37fa64fd1db0ef33c2819636db6",
            amount_usdc=Decimal("5"),
            block_number=2,
            tx_hash="0xb",
            token=USDC_NATIVE,
        ),
    ]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "hit"
    assert result.first_funder == "0x1184d0edb04ad37fa64fd1db0ef33c2819636db6"
    assert result.payload["inbound_count"] == 1
    assert result.payload["external_inbound_count"] == 1
    assert result.payload["protocol_inbound_count"] == 1
    assert result.payload["funding_capital_kind"] == "external"
    assert result.payload["first_protocol_funder"] == protocol
    assert result.payload["has_protocol_inbound"] is True
    assert result.payload["first_funding_token"] == FUNDING_TOKEN_NATIVE_USDC


def test_protocol_only_inbound_is_miss_with_capital_kind() -> None:
    protocol = next(iter(POLYMARKET_PROTOCOL_CONTRACTS))
    rows = [
        InboundTransfer(
            funder=protocol,
            amount_usdc=Decimal("9"),
            block_number=10,
            tx_hash="0xp",
            token=USDC_BRIDGED,
        ),
    ]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "miss"
    assert result.first_funder is None
    assert result.payload["funding_capital_kind"] == "protocol_only"
    assert result.payload["exactness_reason"] == "protocol_only_inbound"
    assert result.payload["has_external_inbound"] is False
    assert result.payload["has_protocol_inbound"] is True
    assert result.payload["protocol_inbound_count"] == 1
    assert result.payload["first_protocol_funder"] == protocol
    assert "first_funder" not in result.payload
    assert "first_funding_token" not in result.payload


def test_empty_window_capital_kind_no_usdc() -> None:
    result = transfers_to_funding_result([], truncated=False)
    assert result.status == "miss"
    assert result.payload["funding_capital_kind"] == "no_usdc_in_window"
    assert result.payload["external_inbound_count"] == 0
    assert result.payload["protocol_inbound_count"] == 0
    assert result.payload["has_external_inbound"] is False
    assert result.payload["has_protocol_inbound"] is False
    assert "first_funding_token" not in result.payload


def test_is_external_inbound_excludes_protocol_and_post_trade_blocks() -> None:
    from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
        POLYMARKET_PROTOCOL_CONTRACTS,
        funding_payload_has_protocol_funder,
        is_external_inbound,
    )

    protocol_addr = next(iter(POLYMARKET_PROTOCOL_CONTRACTS))
    protocol_tx = InboundTransfer(
        funder=protocol_addr,
        amount_usdc=Decimal("500"),
        block_number=100,
        tx_hash="0x1",
        token=USDC_BRIDGED,
    )
    post_trade_tx = InboundTransfer(
        funder="0x1184d0edb04ad37fa64fd1db0ef33c2819636db6",
        amount_usdc=Decimal("500"),
        block_number=105,
        tx_hash="0x2",
        token=USDC_BRIDGED,
    )
    external_tx = InboundTransfer(
        funder="0x1184d0edb04ad37fa64fd1db0ef33c2819636db6",
        amount_usdc=Decimal("500"),
        block_number=99,
        tx_hash="0x3",
        token=USDC_BRIDGED,
    )
    assert is_external_inbound(protocol_tx, max_block=100) is False
    assert is_external_inbound(post_trade_tx, max_block=100) is False
    assert is_external_inbound(external_tx, max_block=100) is True
    assert funding_payload_has_protocol_funder({"first_funder": protocol_addr}) is True
    assert funding_payload_has_protocol_funder({"last_funder": protocol_addr}) is True
    assert (
        funding_payload_has_protocol_funder(
            {"first_funder": "0x1184d0edb04ad37fa64fd1db0ef33c2819636db6"}
        )
        is False
    )


def test_funding_token_label_maps_scanned_contracts_only() -> None:
    assert funding_token_label(USDC_BRIDGED) == FUNDING_TOKEN_USDC_E
    assert funding_token_label(USDC_BRIDGED.upper()) == FUNDING_TOKEN_USDC_E
    assert funding_token_label(USDC_NATIVE) == FUNDING_TOKEN_NATIVE_USDC
    assert funding_token_label("0xdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef") is None
    assert funding_token_label("pUSD") is None


def test_native_external_hit_emits_native_usdc_label() -> None:
    rows = [InboundTransfer("0xf1", Decimal("3"), 50, "0xn", USDC_NATIVE)]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "hit"
    assert result.payload["first_funding_token"] == FUNDING_TOKEN_NATIVE_USDC
    assert result.payload["first_funding_token"] != "USDC"
    assert result.payload["first_funding_usdc"] == "3"


def test_unmapped_token_omits_first_funding_token() -> None:
    unknown = "0x1111111111111111111111111111111111111111"
    rows = [InboundTransfer("0xf1", Decimal("7"), 50, "0xu", unknown)]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "hit"
    assert result.first_funder == "0xf1"
    assert result.payload["first_funding_usdc"] == "7"
    assert "first_funding_token" not in result.payload
    assert funding_token_label(unknown) is None


def test_hit_ready_without_token_label_does_not_invent_or_require_rescan() -> None:
    """FR-004 / FR-004a: unmappable token stays null; hit still funding-ready without rescan."""
    unknown = "0x2222222222222222222222222222222222222222"
    result = transfers_to_funding_result(
        [InboundTransfer("0xf9", Decimal("1"), 9, "0x9", unknown)],
        truncated=False,
    )
    assert result.status == "hit"
    assert result.first_funder == "0xf9"
    assert result.funding_source == "transfer_logs"
    assert result.payload.get("first_funding_token") is None
    assert "pUSD" not in result.payload.values()
