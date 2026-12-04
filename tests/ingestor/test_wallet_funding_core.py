"""Gated wallet/funding Core producer fixtures."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.wallet_funding_core import (
    WalletFundingCoreInputs,
    produce_wallet_funding_core,
)


def test_hit_hydrate_emits_lifetime_fields() -> None:
    trade_ts = datetime(2026, 12, 1, tzinfo=UTC)
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="hit",
            funding_lookup_status="hit",
            archive_start_at=datetime(2026, 11, 1, tzinfo=UTC),
            trade_ts=trade_ts,
            hydrate_payload={
                "source": "data_api_v2",
                "trade_count": 3,
                "market_count": 2,
                "first_trade_ts": 1764547200,
                "resolved_bets": 4,
                "wins": 2,
                "expected_wins": 1.5,
                "truncated": False,
            },
            trade_notional_usdc=Decimal("51"),
            funding_payload={
                "writer": "transfer_logs",
                "writer_schema": "transfer_logs_v2",
                "inbound_count": 1,
                "first_funder": "0xabc",
                "first_funded_at": "2025-11-01T00:00:00+00:00",
                "first_funded_tx_hash": "0xdead",
                "last_funder": "0xabc",
                "last_deposit_at": "2025-11-30T00:00:00+00:00",
                "last_deposit_usdc": "25.5",
            },
            funding_source="transfer_logs",
            first_funding_exact=False,
        )
    )
    assert result.status == "ok"
    assert result.values["wallet_history_complete"] is True
    assert result.values["lifetime_trades"] == 3
    assert result.values["lifetime_markets"] == 2
    assert result.values["lifetime_first_trade_ts"] == "2025-12-01T00:00:00+00:00"
    assert result.values["wallet_age_at_trade"] == (trade_ts.timestamp() - 1764547200)
    assert result.values["lifetime_resolved_bets"] == 4
    assert result.values["lifetime_wins"] == 2
    assert result.values["lifetime_expected_wins"] == 1.5
    assert result.values["first_funder"] == "0xabc"
    assert result.values["first_funded_tx_hash"] == "0xdead"
    assert result.values["secs_funding_to_first_bet"] == (
        1764547200 - datetime(2025, 11, 1, tzinfo=UTC).timestamp()
    )
    assert result.values["last_deposit_to_trade_secs"] == (
        trade_ts.timestamp() - datetime(2025, 11, 30, tzinfo=UTC).timestamp()
    )
    assert result.values["funding_to_notional_ratio"] == 2.0
    assert result.values["funding_route"] is None
    assert result.values["funding_cluster_id"] is None
    assert result.values["wallets_same_first_funder"] is None


def test_partial_hydrate_nulls_lifetime_counts() -> None:
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="partial",
            funding_lookup_status="miss",
            archive_start_at=None,
            hydrate_payload={
                "source": "data_api_v2",
                "trade_count": 9000,
                "market_count": 40,
                "first_trade_ts": 1764547200,
                "truncated": True,
            },
            funding_payload={"writer": "transfer_logs", "inbound_count": 0},
            funding_source="transfer_logs",
        )
    )
    assert result.status == "ok"
    assert result.values["lifetime_trades"] is None
    assert result.values["lifetime_markets"] is None
    assert result.values["lifetime_first_trade_ts"] is None


def test_stub_success_stays_draft() -> None:
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="hit",
            funding_lookup_status="pending",
            archive_start_at=None,
            hydrate_payload={"source": "data_api_stub"},
            funding_payload={"writer": "transfer_logs_stub"},
        )
    )
    assert result.status == "draft"


def test_pending_arms_still_ok_status() -> None:
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="pending",
            funding_lookup_status="pending",
            archive_start_at=None,
            hydrate_payload={"source": "data_api_stub"},
            funding_payload={"writer": "transfer_logs_stub"},
        )
    )
    assert result.status == "ok"
    assert result.values["wallet_hydrate_status"] == "pending"
