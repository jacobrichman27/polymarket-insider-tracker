"""Keep a curated exact first fund when a later Transfer walk is inexact."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.dune_lookup_row import DUNE_EXACTNESS_REASON
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import ProxyFundingModel

__all__ = ["preserve_curated_first_fund"]

_FIRST_FUND_KEYS = (
    "first_funder",
    "first_funded_at",
    "first_funded_tx_hash",
    "first_funded_block",
    "first_funding_usdc",
    "exactness_reason",
)


def preserve_curated_first_fund(
    result: FundingLookupResult, prior: ProxyFundingModel | None
) -> FundingLookupResult:
    """Do not demote a Dune-curated exact first fund with a later inexact Transfer scan."""
    if prior is None or not _should_preserve(result, prior):
        return result
    prior_payload = json_object(prior.payload) or {}
    return _kept_result(result, prior, prior_payload)


def _should_preserve(result: FundingLookupResult, prior: ProxyFundingModel | None) -> bool:
    if prior is None or prior.first_funding_exact is not True:
        return False
    return result.first_funding_exact is not True


def _kept_result(
    result: FundingLookupResult,
    prior: ProxyFundingModel,
    prior_payload: dict[str, object],
) -> FundingLookupResult:
    payload = _copy_first_fund(result.payload, prior_payload)
    return FundingLookupResult(
        status=_kept_status(prior, result),
        funding_source=prior.funding_source or result.funding_source,
        first_funding_exact=True,
        payload=payload,
        owner_address=result.owner_address,
        first_funder=_text(prior_payload.get("first_funder")) or result.first_funder,
        first_funded_at=result.first_funded_at,
        last_funder=result.last_funder,
        last_deposit_at=result.last_deposit_at,
        last_deposit_usdc=result.last_deposit_usdc,
        wallet_created_at=result.wallet_created_at,
        wallet_type=result.wallet_type,
    )


def _copy_first_fund(
    payload: dict[str, object], prior_payload: dict[str, object]
) -> dict[str, object]:
    kept = dict(payload)
    kept.pop("funding_route", None)
    for key in (*_FIRST_FUND_KEYS, "funding_route"):
        if key in prior_payload:
            kept[key] = prior_payload[key]
    kept["exactness_reason"] = prior_payload.get("exactness_reason") or DUNE_EXACTNESS_REASON
    return kept


def _kept_status(prior: ProxyFundingModel, result: FundingLookupResult) -> str:
    if prior.funding_lookup_status == "hit":
        return prior.funding_lookup_status
    return result.status


def _text(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    return text or None
