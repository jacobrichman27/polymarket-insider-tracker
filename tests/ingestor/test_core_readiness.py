"""Core readiness gates including FR-006 weak-only sensitivity."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_producers import (
    wallet_funding_core_from_arm_statuses,
)
from polymarket_insider_tracker.ingestor.archive.core_readiness import (
    lambda_overweight_ready,
    match_once_aggregate_ready,
    wallet_funding_core_ready,
)


def test_wallet_funding_fail_closed_without_honesty() -> None:
    decision = wallet_funding_core_ready(honesty_receipt_present=False, stratified=True)
    assert decision.ready is False
    assert decision.reason == "missing_wallet_funding_honesty"


def test_wallet_funding_fail_closed_without_stratification() -> None:
    decision = wallet_funding_core_ready(honesty_receipt_present=True, stratified=False)
    assert decision.ready is False
    assert decision.reason == "unlabeled_lifetime_archive_hybrid"


def test_lambda_overweight_fail_closed_without_kpi() -> None:
    decision = lambda_overweight_ready(signed_flow_kpi_published=False)
    assert decision.ready is False
    assert decision.reason == "signed_flow_kpi_unpublished"


def test_weak_only_barred_from_primary_unless_sensitivity() -> None:
    barred = match_once_aggregate_ready(
        fingerprint_version="b.v2",
        locked_version="b.v2",
        strength="weak",
        sensitivity_only=False,
    )
    assert barred.ready is False
    assert barred.reason == "weak_only_not_primary"
    allowed = match_once_aggregate_ready(
        fingerprint_version="b.v2",
        locked_version="b.v2",
        strength="weak",
        sensitivity_only=True,
    )
    assert allowed.ready is True


def test_strong_match_once_ready_when_version_locked() -> None:
    decision = match_once_aggregate_ready(
        fingerprint_version="b.v2",
        locked_version="b.v2",
        strength="strong",
    )
    assert decision.ready is True


def test_hydrate_funding_incomplete_keeps_core_gated() -> None:
    for status in ("pending", "failed", "skipped_budget", "miss"):
        decision = wallet_funding_core_from_arm_statuses(
            funding_status=status,
            hydrate_status="pending",
            honesty_receipt_present=False,
            stratified=True,
        )
        assert decision.ready is False
        assert decision.reason == "arm_incomplete"


def test_funding_ok_status_still_gated_without_honesty_receipt() -> None:
    decision = wallet_funding_core_from_arm_statuses(
        funding_status="ok",
        hydrate_status="ok",
        honesty_receipt_present=False,
        stratified=True,
    )
    assert decision.ready is False
    assert decision.reason == "missing_wallet_funding_honesty"
