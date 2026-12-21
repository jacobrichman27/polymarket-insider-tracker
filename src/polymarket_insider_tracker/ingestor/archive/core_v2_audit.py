"""V2 Core validation helpers: receipt locators + trade-time markets join."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from polymarket_insider_tracker.constants import RECEIPT_VALUE_OK
from polymarket_insider_tracker.ingestor.archive.core_producers import receipt_dependent_core
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object

__all__ = [
    "end_date_from_raw_market",
    "gamma_join_issue",
    "markets_join_leak",
    "receipt_locator_issue",
]


def receipt_locator_issue(
    receipt_status: str,
    *,
    log_index: int | None,
    block_number: int | None,
    onchain_direction: str | None,
) -> str | None:
    """Return a violation code when locator Core honesty fails; else None."""
    core = receipt_dependent_core(
        receipt_status,
        log_index=log_index,
        block_number=block_number,
        onchain_direction=onchain_direction,
    )
    if receipt_status not in RECEIPT_VALUE_OK:
        return _non_ok_locator_issue(core.values)
    return _ok_locator_issue(
        receipt_status,
        log_index=log_index,
        block_number=block_number,
        onchain_direction=onchain_direction,
    )


def _non_ok_locator_issue(values: Mapping[str, Any]) -> str | None:
    if values:
        return "non_ok_core_locators_present"
    return None


def _ok_locator_issue(
    receipt_status: str,
    *,
    log_index: int | None,
    block_number: int | None,
    onchain_direction: str | None,
) -> str | None:
    if log_index is None or block_number is None:
        return "ok_partial_missing_log_or_block"
    if receipt_status == "ok" and onchain_direction not in {"buy", "sell"}:
        return "ok_missing_buy_sell_direction"
    return None


def markets_join_leak(
    *,
    trade_ts: datetime,
    latest_known_at: datetime | None,
    asof_known_at: datetime | None,
    latest_question: str | None,
    asof_question: str | None,
    latest_regime: str | None,
    asof_regime: str | None,
) -> str | None:
    """Flag when a latest-only join would leak post-trade market metadata."""
    if not _latest_after_trade(trade_ts, latest_known_at):
        return None
    if asof_known_at == latest_known_at:
        return None
    return _leak_field(
        asof_question=asof_question,
        latest_question=latest_question,
        asof_regime=asof_regime,
        latest_regime=latest_regime,
    )


def _latest_after_trade(trade_ts: datetime, latest_known_at: datetime | None) -> bool:
    return latest_known_at is not None and latest_known_at > trade_ts


def _leak_field(
    *,
    asof_question: str | None,
    latest_question: str | None,
    asof_regime: str | None,
    latest_regime: str | None,
) -> str:
    if asof_question != latest_question:
        return "question_leak"
    if asof_regime != latest_regime:
        return "regime_leak"
    return "known_at_leak"


def gamma_join_issue(*, gamma_status: str | None, has_asof_row: bool) -> str | None:
    """Markets arm status must match presence of a trade-time markets snapshot."""
    status = gamma_status or "not_attempted"
    if has_asof_row and status == "failed":
        return "failed_despite_asof"
    if not has_asof_row and status in RECEIPT_VALUE_OK:
        return "success_without_asof"
    return None


def end_date_from_raw_market(raw: object) -> datetime | None:
    """Parse Gamma ``endDate`` / ``endDateIso`` from stored raw market JSON."""
    raw_map = json_object(raw)
    if raw_map is None:
        return None
    value = raw_map.get("endDate")
    if value is None:
        value = raw_map.get("endDateIso")
    return _parse_end_date(value)


def _parse_end_date(value: object) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
