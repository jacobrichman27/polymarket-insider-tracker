"""λ / imbalance Useful producers — persist early; overweight gated on G-050 KPI."""

from __future__ import annotations

from typing import Any

from polymarket_insider_tracker.ingestor.archive.core_bias import FIELD_OK
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult
from polymarket_insider_tracker.ingestor.archive.useful_readiness import (
    useful_lambda_overweight_ready,
)

__all__ = ["produce_signed_flow_useful"]

_MISSING = "signed_flow_inputs_missing"


def produce_signed_flow_useful(
    *,
    signed_flow_kpi_published: bool,
    kyle_lambda_1h: float | None = None,
    kyle_lambda_24h: float | None = None,
    lambda_percentile: float | None = None,
    size_over_implied_depth: float | None = None,
    buy_imbalance_1h: float | None = None,
) -> ProducerResult:
    """Write λ-family Useful values; overweight readiness stays gated without KPI."""
    gate = useful_lambda_overweight_ready(signed_flow_kpi_published=signed_flow_kpi_published)
    values: dict[str, Any] = {
        "kyle_lambda_1h": kyle_lambda_1h,
        "kyle_lambda_24h": kyle_lambda_24h,
        "lambda_percentile": lambda_percentile,
        "size_over_implied_depth": size_over_implied_depth,
        "buy_imbalance_1h": buy_imbalance_1h,
    }
    field_status = _lambda_field_status(values, gate_ready=gate.ready)
    return ProducerResult(
        status=_lambda_rollup(field_status),
        values=values,
        field_status=field_status,
    )


def _lambda_field_status(values: dict[str, Any], *, gate_ready: bool) -> dict[str, str]:
    if not gate_ready:
        return dict.fromkeys(values, "gated_lambda")
    status: dict[str, str] = {}
    for key, value in values.items():
        status[key] = FIELD_OK if value is not None else _MISSING
    return status


def _lambda_rollup(field_status: dict[str, str]) -> str:
    codes = set(field_status.values())
    if "gated_lambda" in codes:
        return "gated"
    if codes == {FIELD_OK}:
        return FIELD_OK
    return "partial"
