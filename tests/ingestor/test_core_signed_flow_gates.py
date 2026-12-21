"""λ overweight stays gated; convention legs use API side after match-once."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_readiness import lambda_overweight_ready
from polymarket_insider_tracker.ingestor.archive.signed_flow_kpi import (
    convention_canonical_legs,
    lambda_core_allowed,
)


def test_lambda_overweight_rejected_without_kpi_publish() -> None:
    decision = lambda_overweight_ready(signed_flow_kpi_published=False)
    assert decision.ready is False
    assert lambda_core_allowed(kpi_published=False) is False


def test_lambda_overweight_allowed_only_when_published() -> None:
    decision = lambda_overweight_ready(signed_flow_kpi_published=True)
    assert decision.ready is True
    assert lambda_core_allowed(kpi_published=True) is True


def test_convention_canonical_leg_uses_api_side_after_match_once() -> None:
    rows = [
        ("maker", "fp-1", "strong", "BUY"),
        ("taker", "fp-1", "strong", "SELL"),
        ("other", "fp-2", "strong", "BUY"),
    ]
    legs = convention_canonical_legs(rows)
    assert legs == [("maker", "BUY"), ("other", "BUY")]


def test_convention_prefers_tape_order_over_arrival() -> None:
    rows = [
        ("second", "fp-shared", "strong", "BUY"),
        ("first", "fp-shared", "strong", "SELL"),
    ]
    legs = convention_canonical_legs(rows)
    assert legs == [("first", "SELL")]


def test_convention_does_not_invent_aggressor_from_arrival_order() -> None:
    """Second observation on a shared strong FP is dropped, not treated as aggressor."""
    rows = [
        ("first", "fp-shared", "strong", "SELL"),
        ("second", "fp-shared", "strong", "BUY"),
    ]
    legs = convention_canonical_legs(rows)
    assert legs == [("first", "SELL")]
