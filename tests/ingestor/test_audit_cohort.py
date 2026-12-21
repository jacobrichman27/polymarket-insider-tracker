"""Disposable cohort audit aggregates (T060)."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.audit_cohort import (
    TradeAuditRow,
    build_audit_report,
)


def _row(
    *,
    observation_id: str = "o1",
    transaction_hash: str = "0xaaa",
    token_id: str = "1",
    proxy_wallet: str = "0xw1",
    side: str = "BUY",
    price: str = "0.55",
    size_shares: str = "100",
    receipt_status: str = "ok",
    onchain_direction: str | None = "buy",
    log_index: int | None = None,
    block_number: int | None = None,
) -> TradeAuditRow:
    return TradeAuditRow(
        observation_id=observation_id,
        transaction_hash=transaction_hash,
        token_id=token_id,
        proxy_wallet=proxy_wallet,
        side=side,
        price=price,
        size_shares=size_shares,
        receipt_status=receipt_status,
        onchain_direction=onchain_direction,
        log_index=log_index,
        block_number=block_number,
        fill_fingerprint=None,
        fingerprint_version="b.v2",
    )


def test_disagreement_and_collision_rates() -> None:
    rows = [
        _row(observation_id="a", side="BUY", onchain_direction="buy"),
        _row(observation_id="b", side="BUY", onchain_direction="sell", proxy_wallet="0xw2"),
        _row(
            observation_id="c",
            side="BUY",
            onchain_direction="mint",
            receipt_status="partial",
            proxy_wallet="0xw3",
        ),
        _row(
            observation_id="d",
            transaction_hash="0xaaa",
            side="BUY",
            price="0.55",
            size_shares="100",
            proxy_wallet="0xw4",
        ),
    ]
    report = build_audit_report(rows)
    assert report.row_count == 4
    assert report.receipt_status_counts["ok"] == 3
    assert report.receipt_status_counts["partial"] == 1
    assert report.disagreement_counts["agree"] == 2
    assert report.disagreement_counts["complement"] == 1
    assert report.disagreement_counts["mint_merge"] == 1
    assert report.weak_collision_key_count >= 1
    assert report.weak_collision_suspect_keys >= 1
    assert report.strong_fingerprint_rows == 0
    assert report.weak_fingerprint_rows == 4


def test_multi_maker_sweep_grain_counts_distinct_weak_keys() -> None:
    rows = [
        _row(observation_id="1", price="0.40", size_shares="10"),
        _row(observation_id="2", price="0.41", size_shares="10", proxy_wallet="0xw2"),
    ]
    report = build_audit_report(rows)
    assert report.multi_maker_tx_token_groups == 1


def test_pending_notes_receipt_incomplete() -> None:
    report = build_audit_report([_row(receipt_status="pending", onchain_direction=None)])
    assert any("receipt_incomplete" in note for note in report.notes)
