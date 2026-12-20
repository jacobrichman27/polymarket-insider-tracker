"""Signed-flow / aggressor disagreement KPI."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from polymarket_insider_tracker.constants import RECEIPT_VALUE_OK
from polymarket_insider_tracker.ingestor.archive.convention_canonical import (
    convention_canonical_fills,
)

__all__ = [
    "DEFAULT_PUBLISH_MIN_SAMPLE",
    "AggressorStratumClass",
    "DisagreementClass",
    "SignedFlowKpi",
    "classify_aggressor_stratum",
    "classify_disagreement",
    "convention_canonical_legs",
    "convention_signed_side",
    "lambda_core_allowed",
    "receipt_aggressor_side",
]

# Provisional cohort floor aligned with deferred audit A-006 (~1k receipts).
DEFAULT_PUBLISH_MIN_SAMPLE = 1000


class DisagreementClass(StrEnum):
    AGREE = "agree"
    COMPLEMENT = "complement"
    MINT_MERGE = "mint_merge"
    TRUE_MISMATCH = "true_mismatch"
    UNAVAILABLE = "unavailable"


class AggressorStratumClass(StrEnum):
    AGREE = "agree"
    DISAGREE = "disagree"
    UNAVAILABLE = "unavailable"


_CLASSIFIABLE = frozenset(
    {
        DisagreementClass.AGREE.value,
        DisagreementClass.COMPLEMENT.value,
        DisagreementClass.MINT_MERGE.value,
        DisagreementClass.TRUE_MISMATCH.value,
    }
)


@dataclass
class SignedFlowKpi:
    """Cohort counters for receipt vs API side disagreement."""

    counts: dict[str, int] = field(default_factory=dict[str, int])
    published: bool = False
    publish_min_sample: int = DEFAULT_PUBLISH_MIN_SAMPLE

    def observe(self, klass: DisagreementClass) -> None:
        self.counts[klass.value] = self.counts.get(klass.value, 0) + 1
        from polymarket_insider_tracker.ingestor.archive.enrichment_health import (
            record_disagreement,
        )

        record_disagreement(klass.value)

    def classifiable_count(self) -> int:
        return sum(self.counts.get(name, 0) for name in _CLASSIFIABLE)

    def can_publish(self) -> bool:
        return self.classifiable_count() >= self.publish_min_sample

    def publish(self) -> bool:
        """Publish only after a classifiable receipt cohort meets the sample floor."""
        if not self.can_publish():
            return False
        self.published = True
        from polymarket_insider_tracker.ingestor.archive.enrichment_health import (
            set_signed_flow_published,
        )

        set_signed_flow_published(True)
        return True


def _mismatched_class(api: str, onchain: str) -> DisagreementClass:
    if {api, onchain} == {"buy", "sell"}:
        return DisagreementClass.COMPLEMENT
    if "mint" in onchain or "merge" in onchain:
        return DisagreementClass.MINT_MERGE
    return DisagreementClass.TRUE_MISMATCH


def classify_disagreement(
    *,
    api_side: str | None,
    onchain_direction: str | None,
    receipt_status: str | None,
) -> DisagreementClass:
    if receipt_status not in RECEIPT_VALUE_OK:
        return DisagreementClass.UNAVAILABLE
    if onchain_direction is None or api_side is None:
        return DisagreementClass.UNAVAILABLE
    api = api_side.lower()
    onchain = onchain_direction.lower()
    if api == onchain:
        return DisagreementClass.AGREE
    return _mismatched_class(api, onchain)


def _norm_side(value: str | None) -> str | None:
    if value is None:
        return None
    side = value.strip().lower()
    if side in {"buy", "sell"}:
        return side
    return None


def _opposite_side(side: str) -> str:
    return "sell" if side == "buy" else "buy"


def receipt_aggressor_side(
    *,
    proxy_wallet: str,
    maker: str | None,
    taker: str | None,
    wallet_direction: str | None,
) -> str | None:
    """Taker direction when receipt maker/taker identify this wallet's role."""
    if maker is None or taker is None:
        return None
    direction = _norm_side(wallet_direction)
    if direction is None:
        return None
    wallet = proxy_wallet.strip().lower()
    maker_l = maker.strip().lower()
    taker_l = taker.strip().lower()
    if wallet == taker_l:
        return direction
    if wallet == maker_l:
        return _opposite_side(direction)
    return None


def classify_aggressor_stratum(
    *,
    convention_side: str | None,
    receipt_aggressor_side: str | None,
) -> AggressorStratumClass:
    """Convention canonical-leg side vs receipt aggressor; missing evidence is unavailable."""
    convention = _norm_side(convention_side)
    aggressor = _norm_side(receipt_aggressor_side)
    if convention is None or aggressor is None:
        return AggressorStratumClass.UNAVAILABLE
    if convention == aggressor:
        return AggressorStratumClass.AGREE
    return AggressorStratumClass.DISAGREE


def convention_signed_side(*, api_side: str, canonical_leg: bool) -> str | None:
    """Market-tape signed aggregates use API side on the convention canonical leg."""
    if not canonical_leg:
        return None
    return api_side


@dataclass(frozen=True)
class ConventionTupleLeg:
    """Tuple-backed convention leg for classifier fixtures."""

    observation_id: str
    fill_fingerprint: str | None
    strength: str | None
    side: str
    proxy_wallet: str = ""
    taker_wallet: str | None = None
    trade_ts: datetime = field(default_factory=lambda: datetime.fromtimestamp(0, tz=UTC))
    block_number: int | None = None
    log_index: int | None = None


def convention_canonical_legs(
    rows: Sequence[tuple[str, str, str, str]],
) -> list[tuple[str, str]]:
    """Match-once legs with API ``side``; arrival order is not aggressor truth.

    Each row is ``(observation_id, fill_fingerprint, strength, api_side)``.
    Without receipt taker identity, Collection tape order breaks ties.
    """
    legs = [
        ConventionTupleLeg(
            observation_id=obs,
            fill_fingerprint=fingerprint,
            strength=strength,
            side=side,
            log_index=0 if strength == "strong" else None,
        )
        for obs, fingerprint, strength, side in rows
    ]
    kept: list[tuple[str, str]] = []
    for fill in convention_canonical_fills(legs):
        signed = convention_signed_side(api_side=fill.side, canonical_leg=True)
        if signed is not None:
            kept.append((fill.observation_id, signed))
    return kept


def lambda_core_allowed(*, kpi_published: bool) -> bool:
    return kpi_published
