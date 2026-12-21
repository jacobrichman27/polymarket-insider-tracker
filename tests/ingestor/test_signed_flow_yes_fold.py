"""Binary Yes-equivalent fold for convention-signed Useful aggregates."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.signed_flow_yes_fold import (
    fold_signed_flow_fills,
)
from polymarket_insider_tracker.ingestor.archive.useful_market_counts import MarketCountFill
from polymarket_insider_tracker.ingestor.archive.useful_tape_metrics import (
    buy_imbalance,
    signed_flow_usdc,
)

_OUTCOMES = {"yes-token": "Yes", "no-token": "No"}


def _fill(*, token_id: str, side: str, price: str, fingerprint: str) -> MarketCountFill:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    return MarketCountFill(
        trade_ts=now - timedelta(minutes=5),
        proxy_wallet="0xw",
        notional_usdc=Decimal("100"),
        fill_fingerprint=fingerprint,
        strength="strong",
        side=side,
        price=Decimal(price),
        observation_id=fingerprint,
        log_index=1,
        token_id=token_id,
        transaction_hash="0xtx",
        size_shares=Decimal("250"),
    )


def test_no_token_buy_folds_to_yes_sell() -> None:
    fills = [_fill(token_id="no-token", side="BUY", price="0.40", fingerprint="fp-no")]
    folded = fold_signed_flow_fills(fills, subject_token_id="yes-token", token_outcomes=_OUTCOMES)
    assert len(folded) == 1
    assert folded[0].side == "SELL"
    assert folded[0].price == Decimal("0.60")
    assert signed_flow_usdc(folded) == Decimal("-100")
    assert buy_imbalance(folded) == -1.0


def test_unknown_outcomes_keep_subject_token_only() -> None:
    fills = [
        _fill(token_id="yes-token", side="BUY", price="0.55", fingerprint="fp-yes"),
        _fill(token_id="no-token", side="BUY", price="0.45", fingerprint="fp-no"),
    ]
    folded = fold_signed_flow_fills(fills, subject_token_id="yes-token", token_outcomes=None)
    assert [fill.token_id for fill in folded] == ["yes-token"]
    assert signed_flow_usdc(folded) == Decimal("100")


def test_down_token_buy_folds_to_up_sell() -> None:
    outcomes = {"up-token": "Up", "down-token": "Down"}
    fills = [_fill(token_id="down-token", side="BUY", price="0.28", fingerprint="fp-down")]
    folded = fold_signed_flow_fills(fills, subject_token_id="up-token", token_outcomes=outcomes)
    assert len(folded) == 1
    assert folded[0].side == "SELL"
    assert folded[0].price == Decimal("0.72")
    assert signed_flow_usdc(folded) == Decimal("-100")
    assert buy_imbalance(folded) == -1.0


def test_named_binary_buy_folds_to_subject_sell() -> None:
    outcomes = {"fnatic": "Fnatic", "thieves": "100 Thieves"}
    fills = [_fill(token_id="thieves", side="BUY", price="0.69", fingerprint="fp-thieves")]
    folded = fold_signed_flow_fills(fills, subject_token_id="fnatic", token_outcomes=outcomes)
    assert folded[0].side == "SELL"
    assert folded[0].price == Decimal("0.31")
    assert buy_imbalance(folded) == -1.0


def test_multi_outcome_keeps_subject_token_only() -> None:
    outcomes = {"a": "A", "b": "B", "c": "C"}
    fills = [
        _fill(token_id="a", side="BUY", price="0.50", fingerprint="fp-a"),
        _fill(token_id="b", side="BUY", price="0.30", fingerprint="fp-b"),
    ]
    folded = fold_signed_flow_fills(fills, subject_token_id="a", token_outcomes=outcomes)
    assert [fill.token_id for fill in folded] == ["a"]
    assert signed_flow_usdc(folded) == Decimal("100")
