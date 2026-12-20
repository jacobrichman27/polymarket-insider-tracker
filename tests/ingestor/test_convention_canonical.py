"""Signed tape convention: match-once, prefer taker, else tape order."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.convention_canonical import (
    convention_canonical_fills,
    pick_canonical_leg,
)
from polymarket_insider_tracker.ingestor.archive.useful_market_counts import MarketCountFill
from polymarket_insider_tracker.ingestor.archive.useful_tape_metrics import (
    buy_imbalance,
    signed_flow_usdc,
)


def _fill(
    *,
    observation_id: str,
    wallet: str,
    side: str,
    fingerprint: str = "fp-shared",
    taker_wallet: str | None = None,
    maker_wallet: str | None = None,
    log_index: int | None = 1,
    minutes_ago: int = 1,
    transaction_hash: str = "0xtx",
    token_id: str = "yes-token",
    size_shares: Decimal = Decimal("250"),
) -> MarketCountFill:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    return MarketCountFill(
        trade_ts=now - timedelta(minutes=minutes_ago),
        proxy_wallet=wallet,
        notional_usdc=Decimal("100"),
        fill_fingerprint=fingerprint,
        strength="strong",
        side=side,
        price=Decimal("0.4"),
        observation_id=observation_id,
        block_number=10,
        log_index=log_index,
        maker_wallet=maker_wallet,
        taker_wallet=taker_wallet,
        transaction_hash=transaction_hash,
        token_id=token_id,
        size_shares=size_shares,
    )


def test_missing_log_index_does_not_match_once_on_stored_strong() -> None:
    pair = [
        _fill(
            observation_id="maker",
            wallet="0xmaker",
            side="BUY",
            fingerprint="fp-shared",
            log_index=None,
            transaction_hash="0xmaker-tx",
        ),
        _fill(
            observation_id="taker",
            wallet="0xtaker",
            side="SELL",
            fingerprint="fp-shared",
            log_index=None,
            transaction_hash="0xtaker-tx",
        ),
    ]
    kept = convention_canonical_fills(pair)
    assert len(kept) == 2


def test_shared_fingerprint_pair_counts_once_in_signed_flow() -> None:
    pair = [
        _fill(observation_id="maker", wallet="0xmaker", side="BUY", log_index=1),
        _fill(observation_id="taker", wallet="0xtaker", side="SELL", log_index=2),
    ]
    assert len(convention_canonical_fills(pair)) == 1
    assert signed_flow_usdc(pair) != Decimal("0")
    assert buy_imbalance(pair) in {1.0, -1.0}


def test_prefer_taker_when_receipt_identifies_taker() -> None:
    pair = [
        _fill(
            observation_id="maker",
            wallet="0xmaker",
            side="BUY",
            taker_wallet="0xtaker",
            log_index=1,
        ),
        _fill(
            observation_id="taker",
            wallet="0xtaker",
            side="SELL",
            taker_wallet="0xtaker",
            log_index=2,
        ),
    ]
    kept = pick_canonical_leg(pair)
    assert kept.observation_id == "taker"
    assert signed_flow_usdc(pair) == Decimal("-100")
    assert buy_imbalance(pair) == -1.0


def test_tape_order_when_taker_unknown() -> None:
    pair = [
        _fill(observation_id="later", wallet="0xb", side="SELL", log_index=9),
        _fill(observation_id="earlier", wallet="0xa", side="BUY", log_index=2),
    ]
    kept = pick_canonical_leg(pair)
    assert kept.observation_id == "earlier"
    assert signed_flow_usdc(pair) == Decimal("100")


def test_load_order_is_not_canonical_leg() -> None:
    newest_first = [
        _fill(observation_id="second", wallet="0xb", side="SELL", log_index=8),
        _fill(observation_id="first", wallet="0xa", side="BUY", log_index=3),
    ]
    kept = convention_canonical_fills(newest_first)
    assert [fill.observation_id for fill in kept] == ["first"]


def test_distinct_strong_fingerprints_pair_clean_opposite_legs() -> None:
    pair = [
        _fill(
            observation_id="maker",
            wallet="0xmaker",
            side="BUY",
            fingerprint="fp-maker-log",
            log_index=11,
        ),
        _fill(
            observation_id="taker",
            wallet="0xtaker",
            side="SELL",
            fingerprint="fp-taker-log",
            log_index=12,
        ),
    ]
    assert len(convention_canonical_fills(pair)) == 1
    assert signed_flow_usdc(pair) != Decimal("0")


def test_sibling_receipt_taker_selects_undecoded_taker_leg() -> None:
    pair = [
        _fill(
            observation_id="maker",
            wallet="0xmaker",
            side="BUY",
            fingerprint="fp-maker-log",
            maker_wallet="0xmaker",
            taker_wallet="0xtaker",
            log_index=11,
            size_shares=Decimal("250"),
        ),
        _fill(
            observation_id="taker",
            wallet="0xtaker",
            side="SELL",
            fingerprint="fp-taker-log",
            log_index=12,
            size_shares=Decimal("240"),
        ),
    ]
    kept = convention_canonical_fills(pair)
    assert [fill.observation_id for fill in kept] == ["taker"]
    assert signed_flow_usdc(pair) == Decimal("-100")


def test_disagreeing_receipt_roles_do_not_pair_opposite_legs() -> None:
    fills = [
        _fill(
            observation_id="buy",
            wallet="0xbuy",
            side="BUY",
            fingerprint="fp-buy",
            maker_wallet="0xbuy",
            taker_wallet="0xsell",
            log_index=1,
            size_shares=Decimal("100"),
        ),
        _fill(
            observation_id="sell",
            wallet="0xsell",
            side="SELL",
            fingerprint="fp-sell",
            maker_wallet="0xother",
            taker_wallet="0xsell",
            log_index=2,
            size_shares=Decimal("80"),
        ),
    ]
    kept = convention_canonical_fills(fills)
    assert {fill.observation_id for fill in kept} == {"buy", "sell"}


def test_opposite_legs_without_receipt_or_size_match_stay_split() -> None:
    fills = [
        _fill(
            observation_id="buy",
            wallet="0xbuy",
            side="BUY",
            fingerprint="fp-buy",
            log_index=1,
            size_shares=Decimal("100"),
        ),
        _fill(
            observation_id="sell",
            wallet="0xsell",
            side="SELL",
            fingerprint="fp-sell",
            log_index=2,
            size_shares=Decimal("80"),
        ),
    ]
    kept = convention_canonical_fills(fills)
    assert {fill.observation_id for fill in kept} == {"buy", "sell"}


def test_multi_maker_same_size_does_not_collapse() -> None:
    fills = [
        _fill(
            observation_id="m1",
            wallet="0xm1",
            side="SELL",
            fingerprint="fp-m1",
            log_index=1,
        ),
        _fill(
            observation_id="m2",
            wallet="0xm2",
            side="SELL",
            fingerprint="fp-m2",
            log_index=2,
        ),
    ]
    kept = convention_canonical_fills(fills)
    assert {fill.observation_id for fill in kept} == {"m1", "m2"}
