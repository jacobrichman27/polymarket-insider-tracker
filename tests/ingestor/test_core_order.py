"""Admitted-tape locator ordering for Core producers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from polymarket_insider_tracker.ingestor.archive.core_order import (
    TapeOrderLeg,
    sorted_by_tape_order,
)


def test_missing_locators_sort_after_present() -> None:
    ts = datetime(2026, 11, 30, 12, tzinfo=UTC)
    legs = [
        TapeOrderLeg(ts, "obs-null"),
        TapeOrderLeg(ts, "obs-b", block_number=10, log_index=2),
        TapeOrderLeg(ts, "obs-a", block_number=10, log_index=1),
        TapeOrderLeg(ts, "obs-later-block", block_number=11, log_index=0),
    ]
    ordered = sorted_by_tape_order(legs)
    assert [leg.observation_id for leg in ordered] == [
        "obs-a",
        "obs-b",
        "obs-later-block",
        "obs-null",
    ]


def test_earlier_trade_ts_wins() -> None:
    ts = datetime(2026, 11, 30, 12, tzinfo=UTC)
    earlier = TapeOrderLeg(ts - timedelta(minutes=5), "obs-early", block_number=99, log_index=99)
    later = TapeOrderLeg(ts, "obs-late", block_number=1, log_index=1)
    assert sorted_by_tape_order([later, earlier])[0].observation_id == "obs-early"
