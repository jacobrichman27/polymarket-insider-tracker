"""Hydrate arm persists Data API walk results when a fetcher is injected."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import run_hydrate_arm
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
    HydrateWalkResult,
)
from polymarket_insider_tracker.storage.models import ArchiveWalletModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row


@pytest.mark.asyncio
async def test_hydrate_arm_persists_injected_walk() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()

    async def fake_walk(_context: ArmContext) -> HydrateWalkResult:
        return HydrateWalkResult(
            status="hit",
            lifetime_is_first_trade=True,
            payload={"source": "data_api_v2", "trade_count": 0, "truncated": False},
            event_horizon_at=ts,
            pages_used=2,
        )

    async with factory() as session:
        trade = trade_row(observation_id="obs-h2", trade_ts=ts)
        session.add(trade)
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_hydrate=fake_walk,
        )
        status = await run_hydrate_arm(context)
        assert status == "hit"
        row = (
            await session.execute(
                select(ArchiveWalletModel).where(
                    ArchiveWalletModel.proxy_wallet == trade.proxy_wallet
                )
            )
        ).scalar_one()
        assert row.wallet_hydrate_status == "hit"
        assert row.lifetime_is_first_trade is True
        payload = json_object(row.payload)
        assert payload is not None
        assert payload["source"] == "data_api_v2"
    await engine.dispose()
