"""Useful analysis-readiness gate helpers."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.useful_readiness import (
    core_readiness_unchanged_by_useful,
    useful_funding_cluster_ready,
    useful_hydrate_ready,
    useful_identity_ready,
    useful_lambda_overweight_ready,
    useful_wash_ready,
)


def test_wash_gate() -> None:
    assert useful_wash_ready(wash_exclusions_complete=False).reason == "gated_wash"
    assert useful_wash_ready(wash_exclusions_complete=True).ready is True


def test_lambda_gate() -> None:
    assert useful_lambda_overweight_ready(signed_flow_kpi_published=False).reason == "gated_lambda"
    assert useful_lambda_overweight_ready(signed_flow_kpi_published=True).ready is True


def test_lambda_gate_follows_publish_latch_bool() -> None:
    from polymarket_insider_tracker.ingestor.archive.signed_flow_latch import (
        signed_flow_latch_published,
    )

    unpublished = signed_flow_latch_published(
        active_feature_version="b.v20", latched_feature_version=""
    )
    published = signed_flow_latch_published(
        active_feature_version="b.v20", latched_feature_version="b.v20"
    )
    assert useful_lambda_overweight_ready(signed_flow_kpi_published=unpublished).reason == (
        "gated_lambda"
    )
    assert useful_lambda_overweight_ready(signed_flow_kpi_published=published).ready is True


def test_funding_cluster_fail_closed() -> None:
    miss = useful_funding_cluster_ready(exact_external_funder=False, protocol_only_inbound=False)
    assert miss.ready is False
    protocol = useful_funding_cluster_ready(exact_external_funder=False, protocol_only_inbound=True)
    assert protocol.reason == "gated_funding_cluster"


def test_hydrate_and_identity_gates() -> None:
    assert useful_hydrate_ready(wallet_hydrate_status="partial").ready is False
    assert useful_hydrate_ready(wallet_hydrate_status="hit").ready is True
    assert useful_identity_ready(owner_address=None).reason == "gated_identity"
    assert useful_identity_ready(owner_address="0xabc").ready is True


def test_core_readiness_unchanged_helper() -> None:
    assert core_readiness_unchanged_by_useful(core_ready_before=True, core_ready_after=True)
    assert not core_readiness_unchanged_by_useful(core_ready_before=True, core_ready_after=False)
