"""Exact funder cohort query from proxy_funding edges."""

from __future__ import annotations

from datetime import timedelta

import pytest

from polymarket_insider_tracker.ingestor.archive.funding_cluster_query import (
    exact_funder_cohort_async,
)
from polymarket_insider_tracker.storage.models import ProxyFundingModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp


@pytest.mark.asyncio
async def test_cohort_uses_latest_exact_edge_before_trade() -> None:
    engine, factory, _ = await memory_factory()
    trade_ts = stamp()
    async with factory() as session:
        session.add(
            ProxyFundingModel(
                proxy_wallet="0xpeer",
                known_at=trade_ts - timedelta(hours=2),
                funding_lookup_status="hit",
                funding_source="transfer_logs",
                first_funding_exact=True,
                payload={
                    "first_funder": "0xabc",
                    "first_funded_at": (trade_ts - timedelta(days=1)).isoformat(),
                },
            )
        )
        session.add(
            ProxyFundingModel(
                proxy_wallet="0xlate",
                known_at=trade_ts - timedelta(hours=1),
                funding_lookup_status="hit",
                funding_source="transfer_logs",
                first_funding_exact=True,
                payload={
                    "first_funder": "0xabc",
                    "first_funded_at": (trade_ts + timedelta(minutes=1)).isoformat(),
                },
            )
        )
        session.add(
            ProxyFundingModel(
                proxy_wallet="0xinexact",
                known_at=trade_ts - timedelta(hours=1),
                funding_lookup_status="hit",
                funding_source="transfer_logs",
                first_funding_exact=False,
                payload={
                    "first_funder": "0xabc",
                    "first_funded_at": (trade_ts - timedelta(days=2)).isoformat(),
                },
            )
        )
        await session.commit()
        cohort = await exact_funder_cohort_async(session, funder="0xAbC", trade_ts=trade_ts)
    await engine.dispose()
    assert cohort == ["0xpeer"]


@pytest.mark.asyncio
async def test_cohort_uses_event_time_when_known_at_is_after_trade() -> None:
    engine, factory, _ = await memory_factory()
    trade_ts = stamp()
    async with factory() as session:
        session.add(
            ProxyFundingModel(
                proxy_wallet="0xpeer",
                known_at=trade_ts + timedelta(days=2),
                funding_lookup_status="hit",
                funding_source="dune",
                first_funding_exact=True,
                payload={
                    "first_funder": "0xabc",
                    "first_funded_at": (trade_ts - timedelta(days=1)).isoformat(),
                },
            )
        )
        await session.commit()
        cohort = await exact_funder_cohort_async(session, funder="0xabc", trade_ts=trade_ts)
    await engine.dispose()
    assert cohort == ["0xpeer"]
