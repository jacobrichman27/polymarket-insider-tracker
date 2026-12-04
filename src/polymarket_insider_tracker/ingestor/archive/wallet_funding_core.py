"""Wallet/funding Core producers (gated until honesty close)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from polymarket_insider_tracker.ingestor.archive.core_bias import FIELD_OK, core_status_from_fields
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult
from polymarket_insider_tracker.ingestor.archive.funding_cluster_core import (
    ClusterMarketFill,
    exact_funder_cluster_values,
    exact_market_cluster_values,
)
from polymarket_insider_tracker.ingestor.archive.funding_sync import is_stub_funding_payload
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import is_stub_hydrate_payload

__all__ = [
    "WalletFundingCoreInputs",
    "produce_wallet_funding_core",
]


@dataclass(frozen=True)
class WalletFundingCoreInputs:
    wallet_hydrate_status: str | None
    funding_lookup_status: str | None
    archive_start_at: datetime | None
    trade_ts: datetime | None = None
    trade_notional_usdc: Decimal | None = None
    hydrate_payload: object | None = None
    funding_payload: object | None = None
    funding_source: str | None = None
    first_funding_exact: bool | None = None
    owner_address: str | None = None
    wallet_type: str | None = None
    wallet_created_at: datetime | None = None
    lifetime_is_first_trade: bool | None = None
    subject_wallet: str | None = None
    subject_token_id: str | None = None
    subject_fingerprint: str | None = None
    exact_funder_cohort: Sequence[str] = field(default_factory=tuple)
    cluster_market_fills: Sequence[ClusterMarketFill] = field(default_factory=tuple)


def produce_wallet_funding_core(inputs: WalletFundingCoreInputs) -> ProducerResult:
    """Materialize gated wallet/funding Core fields from arm dimensions."""
    values = _core_values(inputs)
    field_status = dict.fromkeys(values, FIELD_OK)
    if _stub_success(inputs):
        return ProducerResult(status="draft", values=values, field_status=field_status)
    status = core_status_from_fields(field_status)
    return ProducerResult(status=status, values=values, field_status=field_status)


def _core_values(inputs: WalletFundingCoreInputs) -> dict[str, Any]:
    hydrate = _hydrate_map(inputs)
    funding = _funding_map(inputs)
    first_trade_ts = _lifetime_first_trade_ts(inputs, hydrate)
    first_funded_at = _funding_str(funding, "first_funded_at")
    last_deposit_at = _funding_str(funding, "last_deposit_at")
    last_deposit_usdc = _funding_str(funding, "last_deposit_usdc")
    first_funder = _funding_str(funding, "first_funder")
    cluster = exact_funder_cluster_values(
        first_funding_exact=inputs.first_funding_exact,
        first_funder=first_funder,
        subject_wallet=inputs.subject_wallet,
        cohort_wallets=inputs.exact_funder_cohort,
    )
    market = exact_market_cluster_values(
        funding_cluster_id=cluster["funding_cluster_id"],
        subject_wallet=inputs.subject_wallet,
        subject_token_id=inputs.subject_token_id,
        subject_fingerprint=inputs.subject_fingerprint,
        fills=inputs.cluster_market_fills,
    )
    return {
        "wallet_hydrate_status": inputs.wallet_hydrate_status,
        "funding_lookup_status": inputs.funding_lookup_status,
        "archive_start_at": _iso(inputs.archive_start_at),
        "wallet_history_complete": _history_complete(inputs.wallet_hydrate_status),
        "funding_source": inputs.funding_source,
        "first_funding_exact": inputs.first_funding_exact,
        "owner_address": inputs.owner_address,
        "wallet_type": inputs.wallet_type,
        "wallet_created_at": _iso(inputs.wallet_created_at),
        "lifetime_is_first_trade": inputs.lifetime_is_first_trade,
        "lifetime_trades": _hit_int(inputs, hydrate, "trade_count"),
        "lifetime_markets": _hit_int(inputs, hydrate, "market_count"),
        "lifetime_first_trade_ts": first_trade_ts,
        "wallet_age_at_trade": _wallet_age_secs(inputs.trade_ts, first_trade_ts),
        "lifetime_resolved_bets": _hit_int(inputs, hydrate, "resolved_bets"),
        "lifetime_wins": _hit_int(inputs, hydrate, "wins"),
        "lifetime_expected_wins": _hit_float(inputs, hydrate, "expected_wins"),
        "first_funder": first_funder,
        "first_funded_at": first_funded_at,
        "first_funded_tx_hash": _funding_str(funding, "first_funded_tx_hash"),
        "last_funder": _funding_str(funding, "last_funder"),
        "last_deposit_at": last_deposit_at,
        "last_deposit_usdc": last_deposit_usdc,
        "funding_route": None,  # needs first-funding tx classify; Transfer path leaves null
        "secs_funding_to_first_bet": _secs_between(first_funded_at, first_trade_ts),
        "last_deposit_to_trade_secs": _secs_to_trade(inputs.trade_ts, last_deposit_at),
        "funding_to_notional_ratio": _funding_ratio(inputs.trade_notional_usdc, last_deposit_usdc),
        "wallets_same_first_funder": cluster["wallets_same_first_funder"],
        "funder_fanout": cluster["funder_fanout"],
        "funding_cluster_id": cluster["funding_cluster_id"],
        "funding_cluster_size": cluster["funding_cluster_size"],
        "cluster_wallets_in_this_market": market["cluster_wallets_in_this_market"],
        "cluster_same_side_share": market["cluster_same_side_share"],
        "counterparty_in_same_cluster": market["counterparty_in_same_cluster"],
        "funded_by_prior_winner": None,
    }


def _history_complete(hydrate_status: str | None) -> bool | None:
    if hydrate_status == "hit":
        return True
    if hydrate_status in {"miss", "failed", "skipped_budget", "pending", None, ""}:
        return False if hydrate_status else None
    return False


def _hit_int(
    inputs: WalletFundingCoreInputs, hydrate: dict[str, Any] | None, key: str
) -> int | None:
    if inputs.wallet_hydrate_status != "hit" or hydrate is None:
        return None
    count = hydrate.get(key)
    return int(count) if isinstance(count, int) and not isinstance(count, bool) else None


def _hit_float(
    inputs: WalletFundingCoreInputs, hydrate: dict[str, Any] | None, key: str
) -> float | None:
    if inputs.wallet_hydrate_status != "hit" or hydrate is None:
        return None
    value = hydrate.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _lifetime_first_trade_ts(
    inputs: WalletFundingCoreInputs, hydrate: dict[str, Any] | None
) -> str | None:
    if inputs.wallet_hydrate_status != "hit" or hydrate is None:
        return None
    raw = hydrate.get("first_trade_ts")
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None
    return datetime.fromtimestamp(raw, tz=UTC).isoformat()


def _wallet_age_secs(trade_ts: datetime | None, first_trade_ts: str | None) -> float | None:
    if trade_ts is None or first_trade_ts is None:
        return None
    first = datetime.fromisoformat(first_trade_ts)
    return (trade_ts - first).total_seconds()


def _secs_between(start_iso: str | None, end_iso: str | None) -> float | None:
    if start_iso is None or end_iso is None:
        return None
    return (datetime.fromisoformat(end_iso) - datetime.fromisoformat(start_iso)).total_seconds()


def _secs_to_trade(trade_ts: datetime | None, start_iso: str | None) -> float | None:
    if trade_ts is None or start_iso is None:
        return None
    return (trade_ts - datetime.fromisoformat(start_iso)).total_seconds()


def _funding_ratio(notional: Decimal | None, last_deposit_usdc: str | None) -> float | None:
    if notional is None or last_deposit_usdc is None:
        return None
    try:
        deposit = Decimal(last_deposit_usdc)
    except InvalidOperation:
        return None
    if deposit <= 0:
        return None
    return float(notional / deposit)


def _funding_str(funding: dict[str, Any] | None, key: str) -> str | None:
    if funding is None:
        return None
    value = funding.get(key)
    return value if isinstance(value, str) and value else None


def _hydrate_map(inputs: WalletFundingCoreInputs) -> dict[str, Any] | None:
    if is_stub_hydrate_payload(inputs.hydrate_payload):
        return None
    return inputs.hydrate_payload if isinstance(inputs.hydrate_payload, dict) else None


def _funding_map(inputs: WalletFundingCoreInputs) -> dict[str, Any] | None:
    if is_stub_funding_payload(inputs.funding_payload):
        return None
    return inputs.funding_payload if isinstance(inputs.funding_payload, dict) else None


def _stub_success(inputs: WalletFundingCoreInputs) -> bool:
    hydrate_bad = inputs.wallet_hydrate_status in {
        "hit",
        "partial",
        "miss",
        "ok",
    } and is_stub_hydrate_payload(inputs.hydrate_payload)
    funding_bad = inputs.funding_lookup_status in {
        "hit",
        "partial",
        "miss",
        "ok",
    } and is_stub_funding_payload(inputs.funding_payload)
    return hydrate_bad or funding_bad


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
