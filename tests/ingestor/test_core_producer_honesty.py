"""Honest Core producers: statuses explain nulls; no fake-ok values."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_producers import (
    evaluate_core_arm_honesty,
    markets_dependent_core,
    receipt_dependent_core,
    registered_producers,
)


def test_receipt_miss_keeps_locator_core_empty() -> None:
    for status in ("failed", "pending", "skipped_budget", "miss"):
        result = receipt_dependent_core(
            status,
            log_index=12,
            block_number=99,
            onchain_direction="buy",
        )
        assert result.status == status
        assert result.values == {}


def test_receipt_ok_exposes_locator_core() -> None:
    result = receipt_dependent_core(
        "ok",
        log_index=7,
        block_number=100,
        onchain_direction="sell",
    )
    assert result.status == "ok"
    assert result.values == {
        "log_index": 7,
        "block_number": 100,
        "onchain_direction": "sell",
    }


def test_markets_failed_keeps_attrs_empty() -> None:
    result = markets_dependent_core(
        "failed",
        market_attrs={"title": "should-not-leak"},
    )
    assert result.status == "failed"
    assert result.values == {}


def test_markets_partial_allows_attrs() -> None:
    result = markets_dependent_core("partial", market_attrs={"title": "Q"})
    assert result.status == "partial"
    assert result.values == {"title": "Q"}


def test_evaluate_honesty_skipped_budget_nulls_receipt_core() -> None:
    report = evaluate_core_arm_honesty(
        {
            "markets": "partial",
            "receipt": "skipped_budget",
            "funding": "pending",
            "hydrate": "pending",
        },
        log_index=1,
        block_number=2,
        onchain_direction="buy",
        market_attrs={"title": "ok-join"},
    )
    assert report.receipt_core.values == {}
    assert report.receipt_core.status == "skipped_budget"
    assert report.markets_core.values == {"title": "ok-join"}
    assert report.wallet_funding.ready is False
    assert report.fake_ok_rejected is False


def test_funding_ok_without_honesty_is_rejected_for_core() -> None:
    report = evaluate_core_arm_honesty(
        {
            "markets": "partial",
            "receipt": "ok",
            "funding": "ok",
            "hydrate": "pending",
        },
        honesty_receipt_present=False,
        stratified=True,
    )
    assert report.fake_ok_rejected is True
    assert report.wallet_funding.ready is False


def test_registered_producers_declare_field_ids() -> None:
    producers = registered_producers()
    assert producers
    assert all(spec.field_ids for spec in producers.values())
    assert "`bet_outcome_prob`" in producers["single_trade_core"].field_ids
