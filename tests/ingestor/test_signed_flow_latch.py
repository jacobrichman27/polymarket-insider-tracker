"""Publish latch is keyed by feature_version and does not auto-flip from rates."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.signed_flow_kpi import (
    DisagreementClass,
    SignedFlowKpi,
)
from polymarket_insider_tracker.ingestor.archive.signed_flow_latch import (
    signed_flow_latch_published,
)


def test_empty_latch_is_unpublished() -> None:
    assert (
        signed_flow_latch_published(
            active_feature_version="b.v20",
            latched_feature_version="",
        )
        is False
    )


def test_mismatched_feature_version_is_unpublished() -> None:
    assert (
        signed_flow_latch_published(
            active_feature_version="b.v20",
            latched_feature_version="b.v19",
        )
        is False
    )


def test_exact_feature_version_match_is_published() -> None:
    assert (
        signed_flow_latch_published(
            active_feature_version="b.v20",
            latched_feature_version="b.v20",
        )
        is True
    )


def test_kpi_publish_does_not_imply_useful_latch() -> None:
    kpi = SignedFlowKpi(publish_min_sample=1)
    kpi.observe(DisagreementClass.AGREE)
    assert kpi.publish() is True
    assert (
        signed_flow_latch_published(
            active_feature_version="b.v20",
            latched_feature_version="",
        )
        is False
    )
