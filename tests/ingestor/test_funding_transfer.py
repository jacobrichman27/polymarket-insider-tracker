"""Transfer-log funding result mapping and genesis exactness."""

from __future__ import annotations

from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    WRITER_SCHEMA,
    InboundTransfer,
    transfers_to_funding_result,
)


def test_transfers_hit_lookback_not_exact() -> None:
    rows = [
        InboundTransfer("0xf1", Decimal("10"), 100, "0xa"),
        InboundTransfer("0xf2", Decimal("5"), 200, "0xb"),
    ]
    result = transfers_to_funding_result(rows, truncated=False)
    assert result.status == "hit"
    assert result.funding_source == "transfer_logs"
    assert result.first_funding_exact is False
    assert result.first_funder == "0xf1"
    assert result.last_funder == "0xf2"
    assert result.payload["first_funded_tx_hash"] == "0xa"
    assert result.payload["writer_schema"] == WRITER_SCHEMA
    assert result.payload["exactness_reason"] == "missing_wallet_created_at"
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
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa")]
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


def test_creation_outside_lookback_not_exact() -> None:
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa")]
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
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa")]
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
    rows = [InboundTransfer("0xf1", Decimal("10"), 500, "0xa")]
    result = transfers_to_funding_result(
        rows,
        truncated=True,
        genesis_bound="2026-12-01T00:00:00+00:00",
        creation_block=400,
        creation_in_window=True,
    )
    assert result.first_funding_exact is False
    assert result.payload["exactness_reason"] == "truncated"
