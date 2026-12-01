"""Wallet/funding Core stays gated until honesty + dualism stratification."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_producers import (
    draft_wallet_funding_core,
)
from polymarket_insider_tracker.ingestor.archive.core_readiness import (
    wallet_funding_dualism_ready,
)


def test_unlabeled_hybrid_fails_closed() -> None:
    decision = wallet_funding_dualism_ready(
        honesty_receipt_present=True,
        wallet_hydrate_status="partial",
        lifetime_path_labeled=False,
        archive_path_labeled=True,
    )
    assert decision.ready is False
    assert decision.reason == "unlabeled_lifetime_archive_hybrid"


def test_missing_hydrate_status_fails_closed() -> None:
    decision = wallet_funding_dualism_ready(
        honesty_receipt_present=True,
        wallet_hydrate_status=None,
        lifetime_path_labeled=True,
        archive_path_labeled=True,
    )
    assert decision.ready is False
    assert decision.reason == "missing_hydrate_status_stratum"


def test_draft_producer_cannot_flip_readiness_without_honesty() -> None:
    result, readiness = draft_wallet_funding_core(
        draft_values={"lifetime_trades": 12, "funding_source": "bridge"},
        honesty_receipt_present=False,
        wallet_hydrate_status="pending",
        lifetime_path_labeled=True,
        archive_path_labeled=True,
    )
    assert result.status == "draft"
    assert result.values["lifetime_trades"] == 12
    assert readiness.ready is False
    assert readiness.reason == "missing_wallet_funding_honesty"


def test_dualism_ready_only_with_honesty_and_labels() -> None:
    decision = wallet_funding_dualism_ready(
        honesty_receipt_present=True,
        wallet_hydrate_status="hit",
        lifetime_path_labeled=True,
        archive_path_labeled=True,
    )
    assert decision.ready is True
