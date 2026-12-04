"""010-equivalent wallet/funding honesty fixture checks."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.wallet_funding_honesty import (
    cohort_honesty_issues,
    fake_success_status,
    hybrid_unlabeled,
)


def test_stub_hydrate_success_rejected() -> None:
    issues = fake_success_status(
        wallet_hydrate_status="hit",
        hydrate_payload={"source": "data_api_stub"},
        funding_lookup_status="pending",
        funding_payload={"writer": "transfer_logs_stub"},
    )
    assert any(issue.code == "stub_hydrate_success" for issue in issues)


def test_unlabeled_hybrid_rejected() -> None:
    issue = hybrid_unlabeled(lifetime_path_labeled=True, archive_path_labeled=False)
    assert issue is not None
    assert issue.code == "unlabeled_lifetime_archive_hybrid"


def test_cohort_clean_when_stratified_and_real() -> None:
    rows = [
        {
            "wallet_hydrate_status": "hit",
            "funding_lookup_status": "miss",
            "hydrate_payload": {"source": "data_api_v2"},
            "funding_payload": {"writer": "transfer_logs"},
            "lifetime_path_labeled": True,
            "archive_path_labeled": True,
        }
    ]
    assert cohort_honesty_issues(rows) == []
