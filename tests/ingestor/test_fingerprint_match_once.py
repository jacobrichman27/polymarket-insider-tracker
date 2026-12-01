"""Match-once dedupe for strong fill fingerprints."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.fingerprint import dedupe_by_strong_fingerprint


def test_shared_strong_log_counts_once() -> None:
    rows = [
        ("obs-maker", "fp-strong-1", "strong"),
        ("obs-taker", "fp-strong-1", "strong"),
    ]
    kept = dedupe_by_strong_fingerprint(rows)
    assert len(kept) == 1
    assert kept[0][0] == "obs-maker"


def test_distinct_strong_fingerprints_both_kept() -> None:
    rows = [
        ("a", "fp-1", "strong"),
        ("b", "fp-2", "strong"),
    ]
    kept = dedupe_by_strong_fingerprint(rows)
    assert [row[0] for row in kept] == ["a", "b"]


def test_weak_rows_not_collapsed_by_strong_dedupe() -> None:
    rows = [
        ("w1", "fp-weak", "weak"),
        ("w2", "fp-weak", "weak"),
        ("s1", "fp-strong", "strong"),
        ("s2", "fp-strong", "strong"),
    ]
    kept = dedupe_by_strong_fingerprint(rows)
    assert [row[0] for row in kept] == ["w1", "w2", "s1"]
