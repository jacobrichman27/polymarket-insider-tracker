"""Convention canonical-leg selection for signed market aggregates.

Prefer the taker fill when any sibling receipt identifies the taker; else pick
one match-once leg by Collection tape order. Pair clean opposite-leg matches
that do not share a strong fingerprint. Arrival / load order is not aggressor
truth. Pairing does not rewrite stored fingerprints.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Protocol, TypeVar

from polymarket_insider_tracker.ingestor.archive.fingerprint import assess_weak_collision

__all__ = [
    "ConventionLeg",
    "convention_canonical_fills",
    "fingerprint_strength_from_log_index",
    "pick_canonical_leg",
    "wallet_is_taker",
]


class ConventionLeg(Protocol):
    @property
    def trade_ts(self) -> datetime: ...

    @property
    def observation_id(self) -> str: ...

    @property
    def block_number(self) -> int | None: ...

    @property
    def log_index(self) -> int | None: ...

    @property
    def proxy_wallet(self) -> str: ...

    @property
    def fill_fingerprint(self) -> str | None: ...

    @property
    def strength(self) -> str | None: ...

    @property
    def taker_wallet(self) -> str | None: ...


T = TypeVar("T", bound=ConventionLeg)


def fingerprint_strength_from_log_index(log_index: int | None) -> str:
    """Strong fingerprints require receipt log_index; presence of a hash is not enough."""
    return "strong" if log_index is not None else "weak"


def wallet_is_taker(*, proxy_wallet: str, taker_wallet: str | None) -> bool:
    if taker_wallet is None or not taker_wallet.strip():
        return False
    return proxy_wallet.strip().lower() == taker_wallet.strip().lower()


def pick_canonical_leg(fills: Sequence[T]) -> T:
    """Prefer a sibling-identified taker leg; else the tape-order first fill."""
    identified = _identified_taker_wallet(fills)
    matched = _legs_for_wallet(fills, identified) if identified else []
    if matched:
        return sorted(matched, key=_leg_tape_order_key)[0]
    takers = [fill for fill in fills if _fill_is_taker(fill)]
    pool: Sequence[T] = takers if takers else fills
    return sorted(pool, key=_leg_tape_order_key)[0]


def convention_canonical_fills(fills: Sequence[T]) -> list[T]:
    """Match-once signed legs: shared strong fingerprints, then clean opposite pairs."""
    collapsed = _collapse_strong_fingerprints(fills)
    return _pair_clean_opposite_matches(collapsed)


def _fill_is_taker(fill: ConventionLeg) -> bool:
    return wallet_is_taker(proxy_wallet=fill.proxy_wallet, taker_wallet=fill.taker_wallet)


def _identified_taker_wallet(fills: Sequence[ConventionLeg]) -> str | None:
    found = {
        fill.taker_wallet.strip().lower()
        for fill in fills
        if fill.taker_wallet and fill.taker_wallet.strip()
    }
    if len(found) != 1:
        return None
    return next(iter(found))


def _legs_for_wallet(fills: Sequence[T], wallet: str) -> list[T]:
    return [fill for fill in fills if fill.proxy_wallet.strip().lower() == wallet]


def _leg_tape_order_key(
    leg: ConventionLeg,
) -> tuple[datetime, bool, int, bool, int, str]:
    """Collection tape-order key; arrival/load order is not aggressor."""
    return (
        leg.trade_ts,
        leg.block_number is None,
        0 if leg.block_number is None else leg.block_number,
        leg.log_index is None,
        0 if leg.log_index is None else leg.log_index,
        leg.observation_id,
    )


def _collapse_strong_fingerprints(fills: Sequence[T]) -> list[T]:
    grouped, passthrough = _partition_strong(fills)
    kept = list(passthrough)
    for group in grouped.values():
        kept.append(pick_canonical_leg(group))
    return kept


def _partition_strong(
    fills: Sequence[T],
) -> tuple[dict[str, list[T]], list[T]]:
    grouped: dict[str, list[T]] = {}
    passthrough: list[T] = []
    for fill in fills:
        key = _strong_key(fill)
        if key is None:
            passthrough.append(fill)
            continue
        grouped.setdefault(key, []).append(fill)
    return grouped, passthrough


def _strong_key(fill: ConventionLeg) -> str | None:
    fingerprint = fill.fill_fingerprint
    if not fingerprint or not _leg_is_strong(fill):
        return None
    return fingerprint


def _leg_is_strong(fill: ConventionLeg) -> bool:
    return fill.log_index is not None


def _pair_clean_opposite_matches(fills: Sequence[T]) -> list[T]:
    grouped: dict[tuple[str, str], list[T]] = {}
    unpaired: list[T] = []
    for fill in fills:
        key = _tx_token_key(fill)
        if key is None:
            unpaired.append(fill)
            continue
        grouped.setdefault(key, []).append(fill)
    kept = list(unpaired)
    for group in grouped.values():
        kept.extend(_keep_match_group(group))
    return kept


def _keep_match_group(group: Sequence[T]) -> list[T]:
    if _should_pair_opposite(group):
        return [pick_canonical_leg(group)]
    return list(group)


def _should_pair_opposite(group: Sequence[ConventionLeg]) -> bool:
    if not _is_clean_opposite_pair(group):
        return False
    if _receipt_links_pair(group):
        return True
    return _same_price_and_size(group)


def _is_clean_opposite_pair(group: Sequence[ConventionLeg]) -> bool:
    if len(group) != 2:
        return False
    return not assess_weak_collision(observation_count=2, same_side_max=_same_side_max(group))


def _same_side_max(group: Sequence[ConventionLeg]) -> int:
    counts: dict[str, int] = {}
    for fill in group:
        side = str(getattr(fill, "side", "") or "").upper()
        counts[side] = counts.get(side, 0) + 1
    return max(counts.values()) if counts else 0


def _tx_token_key(fill: ConventionLeg) -> tuple[str, str] | None:
    tx = str(getattr(fill, "transaction_hash", "") or "").strip().lower()
    token = str(getattr(fill, "token_id", "") or "").strip()
    if not tx or not token:
        return None
    return (tx, token)


def _receipt_links_pair(group: Sequence[ConventionLeg]) -> bool:
    wallets = {fill.proxy_wallet.strip().lower() for fill in group if fill.proxy_wallet.strip()}
    makers, takers = _receipt_role_sets(group)
    if len(wallets) != 2 or len(makers) != 1 or len(takers) != 1:
        return False
    return wallets == makers | takers


def _receipt_role_sets(group: Sequence[ConventionLeg]) -> tuple[set[str], set[str]]:
    makers: set[str] = set()
    takers: set[str] = set()
    for fill in group:
        maker = _fill_maker_wallet(fill)
        taker = str(fill.taker_wallet or "").strip().lower()
        if maker:
            makers.add(maker)
        if taker:
            takers.add(taker)
    return makers, takers


def _fill_maker_wallet(fill: ConventionLeg) -> str:
    maker = getattr(fill, "maker_wallet", None) or getattr(fill, "maker", None)
    return str(maker or "").strip().lower()


def _same_price_and_size(group: Sequence[ConventionLeg]) -> bool:
    prices = {_optional_decimal_key(getattr(fill, "price", None)) for fill in group}
    sizes = {_optional_decimal_key(getattr(fill, "size_shares", None)) for fill in group}
    return None not in prices and None not in sizes and len(prices) == 1 and len(sizes) == 1


def _optional_decimal_key(value: object) -> str | None:
    if value is None or value == "":
        return None
    return format(Decimal(str(value)), "f")
