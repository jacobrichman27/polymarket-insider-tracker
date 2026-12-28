"""Routed deposits stay out of funder clusters."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from polymarket_insider_tracker.ingestor.archive.core_bias import EXPLAINED_ROUTED_FUNDING
from polymarket_insider_tracker.ingestor.archive.dune_exact_funding import (
    preserve_curated_first_fund,
)
from polymarket_insider_tracker.ingestor.archive.funding_cluster_query import (
    exact_funder_cohort_async,
)
from polymarket_insider_tracker.ingestor.archive.funding_route import (
    ROUTE_DIRECT,
    ROUTE_ROUTER_OR_DEPOSIT,
    is_routed_funding,
)
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.wallet_funding_core import (
    WalletFundingCoreInputs,
    produce_wallet_funding_core,
)
from polymarket_insider_tracker.storage.models import ProxyFundingModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp

_FUNDER = "0x" + "ab" * 20


def _payload(route: str, funded_at: datetime) -> dict[str, object]:
    return {
        "writer": "transfer_logs",
        "first_funder": _FUNDER,
        "first_funded_at": funded_at.isoformat(),
        "funding_route": route,
    }


def _row(wallet: str, route: str, funded_at: datetime) -> ProxyFundingModel:
    return ProxyFundingModel(
        proxy_wallet=wallet,
        known_at=funded_at,
        funding_lookup_status="hit",
        funding_source="transfer_logs",
        first_funding_exact=True,
        payload=_payload(route, funded_at),
    )


def test_only_router_or_deposit_is_routed() -> None:
    assert is_routed_funding({"funding_route": ROUTE_ROUTER_OR_DEPOSIT})
    assert not is_routed_funding({"funding_route": ROUTE_DIRECT})
    assert not is_routed_funding(None)


def test_routed_exact_deposit_is_not_clustered() -> None:
    trade_ts = datetime(2026, 12, 1, tzinfo=UTC)
    result = produce_wallet_funding_core(
        WalletFundingCoreInputs(
            wallet_hydrate_status="miss",
            funding_lookup_status="hit",
            archive_start_at=None,
            trade_ts=trade_ts,
            funding_payload=_payload(ROUTE_ROUTER_OR_DEPOSIT, trade_ts - timedelta(days=1)),
            funding_source="transfer_logs",
            first_funding_exact=True,
            subject_wallet="0x" + "cd" * 20,
            exact_funder_cohort=("0xpeer",),
        )
    )
    assert result.values["first_funder"] == _FUNDER
    assert result.values["first_funding_exact"] is True
    for key in ("funding_cluster_id", "funder_fanout", "funded_by_prior_winner"):
        assert result.values[key] is None
        assert result.field_status[key] == EXPLAINED_ROUTED_FUNDING


async def test_cohort_skips_routed_peers() -> None:
    engine, factory, _ = await memory_factory()
    trade_ts = stamp()
    funded = trade_ts - timedelta(days=1)
    try:
        async with factory() as session:
            session.add(_row("0xdirect", ROUTE_DIRECT, funded))
            session.add(_row("0xrouted", ROUTE_ROUTER_OR_DEPOSIT, funded))
            await session.flush()
            cohort = await exact_funder_cohort_async(session, funder=_FUNDER, trade_ts=trade_ts)
    finally:
        await engine.dispose()
    assert cohort == ["0xdirect"]


def test_preserved_first_fund_keeps_its_own_route() -> None:
    prior = _row("0xwallet", ROUTE_ROUTER_OR_DEPOSIT, stamp())
    result = FundingLookupResult(
        status="hit",
        funding_source="transfer_logs",
        first_funding_exact=False,
        payload={"first_funder": "0xother", "funding_route": ROUTE_DIRECT},
    )
    kept = preserve_curated_first_fund(result, prior)
    assert kept.payload["funding_route"] == ROUTE_ROUTER_OR_DEPOSIT
