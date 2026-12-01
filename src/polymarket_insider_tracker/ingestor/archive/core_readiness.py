"""Core analysis readiness gates (FR-005/006/008–010/016)."""

from __future__ import annotations

from dataclasses import dataclass

from polymarket_insider_tracker.ingestor.archive.fingerprint import fingerprint_analysis_ready

__all__ = [
    "CoreReadinessDecision",
    "wallet_funding_core_ready",
    "wallet_funding_dualism_ready",
    "lambda_overweight_ready",
    "match_once_aggregate_ready",
]


@dataclass(frozen=True)
class CoreReadinessDecision:
    ready: bool
    reason: str


def wallet_funding_core_ready(
    *, honesty_receipt_present: bool, stratified: bool
) -> CoreReadinessDecision:
    if not honesty_receipt_present:
        return CoreReadinessDecision(False, "missing_wallet_funding_honesty")
    if not stratified:
        return CoreReadinessDecision(False, "unlabeled_lifetime_archive_hybrid")
    return CoreReadinessDecision(True, "ok")


def wallet_funding_dualism_ready(
    *,
    honesty_receipt_present: bool,
    wallet_hydrate_status: str | None,
    lifetime_path_labeled: bool,
    archive_path_labeled: bool,
) -> CoreReadinessDecision:
    """Fail closed unless hydrate status + lifetime/archive strata are explicit."""
    if wallet_hydrate_status is None or wallet_hydrate_status == "":
        return CoreReadinessDecision(False, "missing_hydrate_status_stratum")
    stratified = lifetime_path_labeled and archive_path_labeled
    return wallet_funding_core_ready(
        honesty_receipt_present=honesty_receipt_present,
        stratified=stratified,
    )


def lambda_overweight_ready(*, signed_flow_kpi_published: bool) -> CoreReadinessDecision:
    if not signed_flow_kpi_published:
        return CoreReadinessDecision(False, "signed_flow_kpi_unpublished")
    return CoreReadinessDecision(True, "ok")


def match_once_aggregate_ready(
    *,
    fingerprint_version: str | None,
    locked_version: str,
    strength: str | None,
    sensitivity_only: bool = False,
) -> CoreReadinessDecision:
    """Primary Core aggregates require strong FP; weak-only needs sensitivity_only (FR-006)."""
    if fingerprint_analysis_ready(
        fingerprint_version=fingerprint_version,
        locked_version=locked_version,
        strength=strength,
        sensitivity_only=sensitivity_only,
    ):
        return CoreReadinessDecision(True, "ok")
    if strength == "weak" and not sensitivity_only:
        return CoreReadinessDecision(False, "weak_only_not_primary")
    return CoreReadinessDecision(False, "fingerprint_not_ready")
