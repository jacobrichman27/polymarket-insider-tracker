"""Two-outcome complementary fold for convention-signed Useful aggregates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import cast

from polymarket_insider_tracker.ingestor.archive.market_context_core import (
    yes_equivalent_price,
)
from polymarket_insider_tracker.ingestor.archive.useful_market_counts import MarketCountFill

__all__ = ["fold_signed_flow_fills"]


def fold_signed_flow_fills(
    fills: Sequence[MarketCountFill],
    *,
    subject_token_id: str,
    token_outcomes: object | None,
) -> list[MarketCountFill]:
    """Fold any two-outcome complement onto the subject token; else keep that token only."""
    subject = subject_token_id.strip()
    if not subject:
        return list(fills)
    if _binary_subject(token_outcomes, subject):
        return _fold_binary(fills, subject, token_outcomes)
    return _subject_token_only(fills, subject)


def _binary_subject(token_outcomes: object | None, subject_token_id: str) -> bool:
    labels = _outcome_labels(token_outcomes)
    if labels is None or len(labels) != 2:
        return False
    subject_label = labels.get(subject_token_id)
    if subject_label is None:
        return False
    return len(set(labels.values())) == 2


def _outcome_labels(token_outcomes: object | None) -> dict[str, str] | None:
    mapping = _as_mapping(token_outcomes)
    if mapping is None or not mapping:
        return None
    labels: dict[str, str] = {}
    for token_id, entry in mapping.items():
        label = _entry_label(entry)
        if label is None:
            return None
        labels[str(token_id)] = label
    return labels


def _as_mapping(value: object | None) -> Mapping[object, object] | None:
    if not isinstance(value, Mapping):
        return None
    return cast(Mapping[object, object], value)


def _entry_label(entry: object) -> str | None:
    mapping = _as_mapping(entry)
    if mapping is not None:
        raw = mapping.get("outcome")
        return str(raw).lower() if raw is not None else None
    if entry is None:
        return None
    return str(entry).lower()


def _fold_binary(
    fills: Sequence[MarketCountFill],
    subject_token_id: str,
    token_outcomes: object | None,
) -> list[MarketCountFill]:
    folded: list[MarketCountFill] = []
    for fill in fills:
        mapped = _fold_one(fill, subject_token_id, token_outcomes)
        if mapped is not None:
            folded.append(mapped)
    return folded


def _fold_one(
    fill: MarketCountFill,
    subject_token_id: str,
    token_outcomes: object | None,
) -> MarketCountFill | None:
    token = fill.token_id.strip()
    if not token:
        return fill
    if token == subject_token_id:
        return fill
    return _flip_to_subject(fill, subject_token_id, token_outcomes)


def _flip_to_subject(
    fill: MarketCountFill,
    subject_token_id: str,
    token_outcomes: object | None,
) -> MarketCountFill | None:
    if fill.price is None:
        return None
    equiv = yes_equivalent_price(
        fill.price,
        source_token_id=fill.token_id,
        target_token_id=subject_token_id,
        token_outcomes=token_outcomes,
    )
    if equiv is None:
        return None
    return _copy_fill(fill, side=_opposite_side(fill.side), price=equiv)


def _subject_token_only(
    fills: Sequence[MarketCountFill], subject_token_id: str
) -> list[MarketCountFill]:
    kept: list[MarketCountFill] = []
    for fill in fills:
        token = fill.token_id.strip()
        if not token or token == subject_token_id:
            kept.append(fill)
    return kept


def _opposite_side(side: str | None) -> str:
    return "SELL" if str(side or "").upper() == "BUY" else "BUY"


def _copy_fill(fill: MarketCountFill, *, side: str, price: Decimal) -> MarketCountFill:
    return MarketCountFill(
        trade_ts=fill.trade_ts,
        proxy_wallet=fill.proxy_wallet,
        notional_usdc=fill.notional_usdc,
        fill_fingerprint=fill.fill_fingerprint,
        strength=fill.strength,
        side=side,
        price=price,
        observation_id=fill.observation_id,
        block_number=fill.block_number,
        log_index=fill.log_index,
        maker_wallet=fill.maker_wallet,
        taker_wallet=fill.taker_wallet,
        transaction_hash=fill.transaction_hash,
        token_id=fill.token_id,
        size_shares=fill.size_shares,
    )
