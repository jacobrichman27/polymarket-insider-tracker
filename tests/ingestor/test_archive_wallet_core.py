"""Archive-path wallet concentration fixtures."""

from __future__ import annotations

from decimal import Decimal

from polymarket_insider_tracker.ingestor.archive.archive_wallet_core import (
    ArchiveWalletPriorFill,
    produce_archive_wallet_core,
)


def test_event_and_series_concentration() -> None:
    priors = [
        ArchiveWalletPriorFill("e1", "sports", Decimal("10")),
        ArchiveWalletPriorFill("e1", "sports", Decimal("10")),
        ArchiveWalletPriorFill("e2", "politics", Decimal("20")),
    ]
    result = produce_archive_wallet_core(
        subject_event_id="e1",
        subject_series_slug="sports",
        prior_fills=priors,
    )
    assert result.status == "ok"
    assert result.values["event_concentration"] == 0.5
    assert result.values["category_concentration"] == 0.5


def test_missing_subject_keys_null() -> None:
    result = produce_archive_wallet_core(
        subject_event_id=None,
        subject_series_slug=None,
        prior_fills=[ArchiveWalletPriorFill("e1", "sports", Decimal("10"))],
    )
    assert result.values["event_concentration"] is None
    assert result.values["category_concentration"] is None
