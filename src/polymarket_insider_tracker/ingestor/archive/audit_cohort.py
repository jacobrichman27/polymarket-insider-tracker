"""Disposable-cohort honesty audit aggregates (T060 / A-003–A-006)."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from polymarket_insider_tracker.archive_defaults import DEFAULT_FINGERPRINT_VERSION
from polymarket_insider_tracker.constants import RECEIPT_VALUE_OK
from polymarket_insider_tracker.ingestor.archive.fingerprint import (
    FingerprintResult,
    assess_weak_collision,
    compute_fill_fingerprint,
)
from polymarket_insider_tracker.ingestor.archive.signed_flow_kpi import classify_disagreement


def _empty_notes() -> list[str]:
    return []


__all__ = [
    "AuditCohortReport",
    "TradeAuditRow",
    "build_audit_report",
    "rows_from_mappings",
]


@dataclass(frozen=True)
class TradeAuditRow:
    """Minimal trade fields needed for cohort honesty rates."""

    observation_id: str
    transaction_hash: str
    token_id: str
    proxy_wallet: str
    side: str
    price: str
    size_shares: str
    receipt_status: str
    onchain_direction: str | None
    log_index: int | None
    block_number: int | None
    fill_fingerprint: str | None
    fingerprint_version: str | None


@dataclass
class AuditCohortReport:
    """Rates for A-003–A-006 on an exported disposable cohort."""

    row_count: int
    receipt_status_counts: dict[str, int]
    disagreement_counts: dict[str, int]
    weak_collision_key_count: int
    weak_collision_suspect_keys: int
    strong_fingerprint_rows: int
    weak_fingerprint_rows: int
    multi_maker_tx_token_groups: int
    notes: list[str] = field(default_factory=_empty_notes)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_audit_report(
    rows: Sequence[TradeAuditRow],
    *,
    fingerprint_version: str = DEFAULT_FINGERPRINT_VERSION,
) -> AuditCohortReport:
    """Compute collision / rematerialize / sweep / disagreement histograms."""
    status_counts = Counter(row.receipt_status for row in rows)
    disagreement = _disagreement_histogram(rows)
    weak_keys, weak_suspects = _weak_collision_stats(rows, fingerprint_version)
    strong_n, weak_n = _strength_counts(rows, fingerprint_version)
    multi = _multi_maker_groups(rows, fingerprint_version)
    notes = _honesty_notes(status_counts)
    return AuditCohortReport(
        row_count=len(rows),
        receipt_status_counts=dict(status_counts),
        disagreement_counts=disagreement,
        weak_collision_key_count=weak_keys,
        weak_collision_suspect_keys=weak_suspects,
        strong_fingerprint_rows=strong_n,
        weak_fingerprint_rows=weak_n,
        multi_maker_tx_token_groups=multi,
        notes=notes,
    )


def rows_from_mappings(raw: Iterable[Mapping[str, Any]]) -> list[TradeAuditRow]:
    """Build typed rows from SQLAlchemy / JSON mappings."""
    return [_row_from_mapping(entry) for entry in raw]


def _row_from_mapping(entry: Mapping[str, Any]) -> TradeAuditRow:
    return TradeAuditRow(
        observation_id=str(entry["observation_id"]),
        transaction_hash=str(entry["transaction_hash"]),
        token_id=str(entry["token_id"]),
        proxy_wallet=str(entry["proxy_wallet"]),
        side=str(entry["side"]),
        price=str(entry["price"]),
        size_shares=str(entry["size_shares"]),
        receipt_status=str(entry["receipt_status"]),
        onchain_direction=_optional_str(entry.get("onchain_direction")),
        log_index=_optional_int(entry.get("log_index")),
        block_number=_optional_int(entry.get("block_number")),
        fill_fingerprint=_optional_str(entry.get("fill_fingerprint")),
        fingerprint_version=_optional_str(entry.get("fingerprint_version")),
    )


def _disagreement_histogram(rows: Sequence[TradeAuditRow]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for row in rows:
        klass = classify_disagreement(
            api_side=row.side,
            onchain_direction=row.onchain_direction,
            receipt_status=row.receipt_status,
        )
        counts[klass.value] += 1
    return dict(counts)


def _weak_collision_stats(
    rows: Sequence[TradeAuditRow], fingerprint_version: str
) -> tuple[int, int]:
    groups = _group_by_weak_key(rows, fingerprint_version)
    suspects = sum(1 for members in groups.values() if _is_weak_suspect(members))
    return len(groups), suspects


def _group_by_weak_key(
    rows: Sequence[TradeAuditRow], fingerprint_version: str
) -> dict[str, list[TradeAuditRow]]:
    groups: dict[str, list[TradeAuditRow]] = defaultdict(list)
    for row in rows:
        key = _weak_key(row, fingerprint_version)
        if key is not None:
            groups[key].append(row)
    return groups


def _is_weak_suspect(members: Sequence[TradeAuditRow]) -> bool:
    side_counts = Counter(member.side.lower() for member in members)
    return assess_weak_collision(
        observation_count=len(members),
        same_side_max=max(side_counts.values(), default=0),
    )


def _strength_counts(rows: Sequence[TradeAuditRow], fingerprint_version: str) -> tuple[int, int]:
    strengths = [
        result.strength
        for row in rows
        if (result := _compute(row, fingerprint_version)) is not None
    ]
    return strengths.count("strong"), strengths.count("weak")


def _multi_maker_groups(rows: Sequence[TradeAuditRow], fingerprint_version: str) -> int:
    """Count (tx, token) groups with >1 distinct weak fingerprint (sweep grain)."""
    by_tx_token: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in rows:
        key = _weak_key(row, fingerprint_version)
        if key is None:
            continue
        by_tx_token[(row.transaction_hash.lower(), row.token_id)].add(key)
    return sum(1 for keys in by_tx_token.values() if len(keys) > 1)


def _weak_key(row: TradeAuditRow, fingerprint_version: str) -> str | None:
    result = compute_fill_fingerprint(
        transaction_hash=row.transaction_hash,
        token_id=row.token_id,
        fingerprint_version=fingerprint_version,
        log_index=None,
        price=row.price,
        size_shares=row.size_shares,
    )
    return result.fill_fingerprint


def _compute(row: TradeAuditRow, fingerprint_version: str) -> FingerprintResult | None:
    try:
        return compute_fill_fingerprint(
            transaction_hash=row.transaction_hash,
            token_id=row.token_id,
            fingerprint_version=row.fingerprint_version or fingerprint_version,
            log_index=row.log_index,
            price=row.price,
            size_shares=row.size_shares,
        )
    except ValueError:
        return None


def _honesty_notes(status_counts: Counter[str]) -> list[str]:
    notes: list[str] = []
    pending = status_counts.get("pending", 0)
    if pending:
        notes.append(f"receipt_incomplete: {pending} rows still pending")
    done = sum(status_counts.get(name, 0) for name in RECEIPT_VALUE_OK)
    if done == 0:
        notes.append("no ok/partial receipts — A-006 histogram is unavailable-heavy")
    return notes


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value)
    return None
