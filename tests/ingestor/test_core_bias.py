"""Core field honesty reason rollup."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_bias import (
    BIAS_BUY_SIDE_EXPOSURE_PROXY,
    BIAS_PRIOR_PRINTS_LIMIT,
    FIELD_OK,
    STATUS_DEGRADED,
    combine_producer_results,
    core_status_from_fields,
)
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult


def test_explained_proxy_does_not_degrade_status() -> None:
    status = core_status_from_fields({"bet_outcome_prob": BIAS_BUY_SIDE_EXPOSURE_PROXY})
    assert status == FIELD_OK


def test_prior_prints_limit_degrades_status() -> None:
    status = core_status_from_fields({"price_before_24h": BIAS_PRIOR_PRINTS_LIMIT})
    assert status == STATUS_DEGRADED


def test_combine_producer_results_merges_honesty() -> None:
    left = ProducerResult(
        status=FIELD_OK,
        values={"a": 1},
        field_status={"a": FIELD_OK},
    )
    right = ProducerResult(
        status=STATUS_DEGRADED,
        values={"b": None},
        field_status={"b": BIAS_PRIOR_PRINTS_LIMIT},
    )
    merged = combine_producer_results(left, right)
    assert merged.values == {"a": 1, "b": None}
    assert merged.field_status["a"] == FIELD_OK
    assert merged.field_status["b"] == BIAS_PRIOR_PRINTS_LIMIT
    assert merged.status == STATUS_DEGRADED
