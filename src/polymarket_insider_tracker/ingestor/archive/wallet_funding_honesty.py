"""Wallet/funding dualism honesty checks (010-equivalent / A-013–A-014)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from polymarket_insider_tracker.ingestor.archive.funding_sync import is_stub_funding_payload
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import is_stub_hydrate_payload

__all__ = [
    "HonestyIssue",
    "cohort_honesty_issues",
    "fake_success_status",
    "hybrid_unlabeled",
    "missing_status_stratum",
]

_SUCCESS = frozenset({"hit", "ok", "partial", "miss"})


@dataclass(frozen=True)
class HonestyIssue:
    code: str
    detail: str


def missing_status_stratum(
    *, wallet_hydrate_status: str | None, funding_lookup_status: str | None
) -> HonestyIssue | None:
    if wallet_hydrate_status is None or wallet_hydrate_status == "":
        return HonestyIssue("missing_hydrate_status_stratum", "wallet_hydrate_status required")
    if funding_lookup_status is None or funding_lookup_status == "":
        return HonestyIssue("missing_funding_status_stratum", "funding_lookup_status required")
    return None


def hybrid_unlabeled(
    *, lifetime_path_labeled: bool, archive_path_labeled: bool
) -> HonestyIssue | None:
    if lifetime_path_labeled and archive_path_labeled:
        return None
    return HonestyIssue(
        "unlabeled_lifetime_archive_hybrid",
        "lifetime and archive paths must both be labeled",
    )


def fake_success_status(
    *,
    wallet_hydrate_status: str | None,
    hydrate_payload: object | None,
    funding_lookup_status: str | None,
    funding_payload: object | None,
) -> list[HonestyIssue]:
    issues: list[HonestyIssue] = []
    if wallet_hydrate_status in _SUCCESS and is_stub_hydrate_payload(hydrate_payload):
        issues.append(
            HonestyIssue(
                "stub_hydrate_success", f"hydrate status={wallet_hydrate_status} with stub"
            )
        )
    if funding_lookup_status in _SUCCESS and is_stub_funding_payload(funding_payload):
        issues.append(
            HonestyIssue(
                "stub_funding_success", f"funding status={funding_lookup_status} with stub"
            )
        )
    return issues


def cohort_honesty_issues(rows: Sequence[Mapping[str, Any]]) -> list[HonestyIssue]:
    """Collect dualism / stub-success issues across a featured cohort sample."""
    found: list[HonestyIssue] = []
    for row in rows:
        missing = missing_status_stratum(
            wallet_hydrate_status=_as_str(row.get("wallet_hydrate_status")),
            funding_lookup_status=_as_str(row.get("funding_lookup_status")),
        )
        if missing is not None:
            found.append(missing)
        found.extend(
            fake_success_status(
                wallet_hydrate_status=_as_str(row.get("wallet_hydrate_status")),
                hydrate_payload=row.get("hydrate_payload"),
                funding_lookup_status=_as_str(row.get("funding_lookup_status")),
                funding_payload=row.get("funding_payload"),
            )
        )
        hybrid = hybrid_unlabeled(
            lifetime_path_labeled=bool(row.get("lifetime_path_labeled", True)),
            archive_path_labeled=bool(row.get("archive_path_labeled", True)),
        )
        if hybrid is not None:
            found.append(hybrid)
    return found


def _as_str(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text else None
