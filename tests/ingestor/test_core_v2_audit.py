"""V2 Core helpers: locator honesty and trade-time markets join leaks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from polymarket_insider_tracker.ingestor.archive.core_v2_audit import (
    end_date_from_raw_market,
    gamma_join_issue,
    markets_join_leak,
    receipt_locator_issue,
)


def test_receipt_ok_requires_locators_and_direction() -> None:
    assert receipt_locator_issue("ok", log_index=1, block_number=2, onchain_direction="buy") is None
    assert (
        receipt_locator_issue("ok", log_index=None, block_number=2, onchain_direction="buy")
        == "ok_partial_missing_log_or_block"
    )
    assert (
        receipt_locator_issue("ok", log_index=1, block_number=2, onchain_direction="unknown")
        == "ok_missing_buy_sell_direction"
    )


def test_receipt_failed_core_view_stays_empty() -> None:
    assert (
        receipt_locator_issue(
            "failed",
            log_index=9,
            block_number=9,
            onchain_direction="buy",
        )
        is None
    )


def test_markets_join_detects_post_trade_question_leak() -> None:
    ts = datetime(2026, 11, 30, tzinfo=UTC)
    assert (
        markets_join_leak(
            trade_ts=ts,
            latest_known_at=ts - timedelta(minutes=5),
            asof_known_at=ts - timedelta(minutes=5),
            latest_question="Q",
            asof_question="Q",
            latest_regime="a",
            asof_regime="a",
        )
        is None
    )
    assert (
        markets_join_leak(
            trade_ts=ts,
            latest_known_at=ts + timedelta(hours=1),
            asof_known_at=ts - timedelta(hours=1),
            latest_question="NEW",
            asof_question="OLD",
            latest_regime="a",
            asof_regime="a",
        )
        == "question_leak"
    )


def test_gamma_join_matches_asof_presence() -> None:
    assert gamma_join_issue(gamma_status="partial", has_asof_row=True) is None
    assert gamma_join_issue(gamma_status="failed", has_asof_row=False) is None
    assert gamma_join_issue(gamma_status="failed", has_asof_row=True) == "failed_despite_asof"
    assert gamma_join_issue(gamma_status="partial", has_asof_row=False) == "success_without_asof"


def test_end_date_from_raw_market_parses_zulu() -> None:
    parsed = end_date_from_raw_market({"endDate": "2026-12-01T22:00:00Z"})
    assert parsed == datetime(2026, 12, 1, 22, 0, tzinfo=UTC)
    assert end_date_from_raw_market({}) is None
