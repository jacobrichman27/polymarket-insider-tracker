"""Dual-stratum signed-flow evidence pack (not the Useful publish latch)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from polymarket_insider_tracker.ingestor.archive.convention_canonical import (
    convention_canonical_fills,
)
from polymarket_insider_tracker.ingestor.archive.signed_flow_kpi import (
    DEFAULT_PUBLISH_MIN_SAMPLE,
    AggressorStratumClass,
    DisagreementClass,
    classify_aggressor_stratum,
    classify_disagreement,
    receipt_aggressor_side,
)

__all__ = [
    "SignedFlowEvidencePack",
    "SignedFlowFill",
    "build_signed_flow_evidence_pack",
]


@dataclass(frozen=True)
class SignedFlowFill:
    """One enriched fill scored into the dual-stratum evidence pack."""

    observation_id: str
    proxy_wallet: str
    side: str
    receipt_status: str
    onchain_direction: str | None
    fill_fingerprint: str | None
    fingerprint_strength: str
    maker: str | None = None
    taker: str | None = None
    trade_ts: datetime = datetime(1970, 1, 1, tzinfo=UTC)
    block_number: int | None = None
    log_index: int | None = None
    transaction_hash: str = ""
    token_id: str = ""
    price: Decimal | None = None
    size_shares: Decimal | None = None

    @property
    def strength(self) -> str:
        return self.fingerprint_strength

    @property
    def taker_wallet(self) -> str | None:
        return self.taker

    @property
    def maker_wallet(self) -> str | None:
        return self.maker


@dataclass(frozen=True)
class SignedFlowEvidencePack:
    """Append-only dual-stratum histogram + honesty notes."""

    feature_version: str
    proof_cohort_id: str
    wallet_side_counts: dict[str, int]
    wallet_side_rates: dict[str, float]
    aggressor_stratum_counts: dict[str, int]
    aggressor_stratum_rates: dict[str, float]
    classifiable_n: int
    shortfall_note: str | None
    a007_note: str
    a008_note: str
    worked_aggressor_example: dict[str, str] | None
    aggressor_none_observed_note: str | None
    recorded_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_signed_flow_evidence_pack(
    fills: Sequence[SignedFlowFill],
    *,
    feature_version: str,
    proof_cohort_id: str,
    publish_min_sample: int = DEFAULT_PUBLISH_MIN_SAMPLE,
    recorded_at: datetime | None = None,
) -> SignedFlowEvidencePack:
    wallet_counts = _wallet_side_counts(fills)
    classifiable_n = _classifiable_n(wallet_counts)
    aggressor_counts, example = _aggressor_counts_and_example(fills)
    stamp = recorded_at if recorded_at is not None else datetime.now(UTC)
    return SignedFlowEvidencePack(
        feature_version=feature_version,
        proof_cohort_id=proof_cohort_id,
        wallet_side_counts=wallet_counts,
        wallet_side_rates=_rates(wallet_counts),
        aggressor_stratum_counts=aggressor_counts,
        aggressor_stratum_rates=_rates(aggressor_counts),
        classifiable_n=classifiable_n,
        shortfall_note=_shortfall_note(classifiable_n, publish_min_sample),
        a007_note=_a007_note(wallet_counts),
        a008_note=_a008_note(wallet_counts),
        worked_aggressor_example=example,
        aggressor_none_observed_note=_none_observed_note(example),
        recorded_at=stamp.isoformat(),
    )


def _wallet_side_counts(fills: Sequence[SignedFlowFill]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for fill in fills:
        klass = classify_disagreement(
            api_side=fill.side,
            onchain_direction=fill.onchain_direction,
            receipt_status=fill.receipt_status,
        )
        counts[klass.value] += 1
    return _closed_counts(counts, tuple(item.value for item in DisagreementClass))


def _classifiable_n(wallet_counts: dict[str, int]) -> int:
    skip = {"unavailable"}
    return sum(n for key, n in wallet_counts.items() if key not in skip)


def _closed_counts(counts: Counter[str], keys: tuple[str, ...]) -> dict[str, int]:
    return {key: counts.get(key, 0) for key in keys}


def _rates(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    if total <= 0:
        return dict.fromkeys(counts, 0.0)
    return {key: value / total for key, value in counts.items()}


def _shortfall_note(classifiable_n: int, publish_min_sample: int) -> str | None:
    if classifiable_n >= publish_min_sample:
        return None
    return (
        f"classifiable_n={classifiable_n} below provisional floor {publish_min_sample}; "
        "dual-stratum evidence still required; no fabricated volume"
    )


def _a007_note(wallet_counts: dict[str, int]) -> str:
    mint_merge_n = wallet_counts.get("mint_merge", 0)
    if mint_merge_n == 0:
        return "A-007 mint/merge deferred/not blocking; mint_merge unobserved in this cohort"
    return f"A-007 mint/merge observed n={mint_merge_n}; still not a 013 close requirement"


def _a008_note(wallet_counts: dict[str, int]) -> str:
    mismatch_n = wallet_counts.get("true_mismatch", 0)
    if mismatch_n == 0:
        return "A-008 true_mismatch residual unobserved/sparse; non-blocking for publish latch"
    return (
        f"A-008 true_mismatch n={mismatch_n}; residual sample noted; "
        "incomplete residual review does not block the publish latch"
    )


def _none_observed_note(example: dict[str, str] | None) -> str | None:
    if example is not None:
        return None
    return "no maker/taker aggressor evidence observed in this cohort"


def _aggressor_counts_and_example(
    fills: Sequence[SignedFlowFill],
) -> tuple[dict[str, int], dict[str, str] | None]:
    kept = convention_canonical_fills(_with_fingerprint_fallback(fills))
    counts: Counter[str] = Counter()
    example: dict[str, str] | None = None
    for fill in kept:
        aggressor = _aggressor_side_for_match(fill, fills)
        label = classify_aggressor_stratum(
            convention_side=fill.side,
            receipt_aggressor_side=aggressor,
        )
        counts[label.value] += 1
        example = _maybe_example(example, fill, fill.side, aggressor, label)
    closed = _closed_counts(counts, tuple(item.value for item in AggressorStratumClass))
    return closed, example


def _with_fingerprint_fallback(
    fills: Sequence[SignedFlowFill],
) -> list[SignedFlowFill]:
    out: list[SignedFlowFill] = []
    for fill in fills:
        if fill.fill_fingerprint:
            out.append(fill)
            continue
        out.append(
            SignedFlowFill(
                observation_id=fill.observation_id,
                proxy_wallet=fill.proxy_wallet,
                side=fill.side,
                receipt_status=fill.receipt_status,
                onchain_direction=fill.onchain_direction,
                fill_fingerprint=fill.observation_id,
                fingerprint_strength=fill.fingerprint_strength,
                maker=fill.maker,
                taker=fill.taker,
                trade_ts=fill.trade_ts,
                block_number=fill.block_number,
                log_index=fill.log_index,
                transaction_hash=fill.transaction_hash,
                token_id=fill.token_id,
                price=fill.price,
                size_shares=fill.size_shares,
            )
        )
    return out


def _aggressor_side_for_match(
    canonical: SignedFlowFill,
    fills: Sequence[SignedFlowFill],
) -> str | None:
    for fill in _match_siblings(canonical, fills):
        side = receipt_aggressor_side(
            proxy_wallet=fill.proxy_wallet,
            maker=fill.maker,
            taker=fill.taker,
            wallet_direction=fill.onchain_direction or fill.side,
        )
        if side is not None:
            return side
    return None


def _match_siblings(
    canonical: SignedFlowFill, fills: Sequence[SignedFlowFill]
) -> list[SignedFlowFill]:
    matched = _siblings_by_match_key(canonical, fills)
    if matched:
        return matched
    return _siblings_by_fingerprint(canonical, fills)


def _siblings_by_match_key(
    canonical: SignedFlowFill, fills: Sequence[SignedFlowFill]
) -> list[SignedFlowFill]:
    match_key = _opposite_match_key(canonical)
    if match_key is None:
        return []
    matched = [fill for fill in fills if _opposite_match_key(fill) == match_key]
    if len(matched) != 2:
        return []
    return matched


def _siblings_by_fingerprint(
    canonical: SignedFlowFill, fills: Sequence[SignedFlowFill]
) -> list[SignedFlowFill]:
    fp_key = canonical.fill_fingerprint or canonical.observation_id
    return [fill for fill in fills if (fill.fill_fingerprint or fill.observation_id) == fp_key]


def _opposite_match_key(fill: SignedFlowFill) -> tuple[str, str] | None:
    tx = fill.transaction_hash.strip().lower()
    token = fill.token_id.strip()
    if not tx or not token:
        return None
    return (tx, token)


def _maybe_example(
    current: dict[str, str] | None,
    fill: SignedFlowFill,
    convention_side: str,
    aggressor: str | None,
    label: AggressorStratumClass,
) -> dict[str, str] | None:
    if current is not None:
        return current
    if label is AggressorStratumClass.UNAVAILABLE or aggressor is None:
        return None
    return {
        "observation_id": fill.observation_id,
        "convention_side": convention_side,
        "receipt_aggressor_side": aggressor,
        "label": label.value,
    }
