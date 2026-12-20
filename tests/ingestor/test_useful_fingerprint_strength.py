"""Useful priors derive fingerprint strength from receipt log_index."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.useful_snapshot_build import (
    market_fill_from_row,
)


def test_log_index_marks_fingerprint_strong() -> None:
    fill = market_fill_from_row(
        (
            datetime(2026, 12, 19, 12, 0, tzinfo=UTC),
            "0xw",
            Decimal("100"),
            "fp-1",
            "BUY",
            Decimal("0.4"),
            "obs-1",
            10,
            7,
            "0xm",
            "0xt",
            "0xtx",
            "yes-token",
            Decimal("250"),
        )
    )
    assert fill.strength == "strong"
    assert fill.log_index == 7


def test_missing_log_index_marks_fingerprint_weak() -> None:
    fill = market_fill_from_row(
        (
            datetime(2026, 12, 19, 12, 0, tzinfo=UTC),
            "0xw",
            Decimal("100"),
            "fp-weak",
            "SELL",
            Decimal("0.4"),
            "obs-2",
            None,
            None,
            None,
            None,
            "0xtx",
            "yes-token",
            Decimal("250"),
        )
    )
    assert fill.strength == "weak"
