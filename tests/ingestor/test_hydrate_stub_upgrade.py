"""Stub pending hydrate is upgraded when a real walk runner is available."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import run_hydrate_arm
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import HydrateWalkResult
from polymarket_insider_tracker.storage.models import ArchiveWalletModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row


@pytest.mark.asyncio
async def test_stub_pending_upgraded_when_fetcher_present() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()

    async def fake_walk(_context: ArmContext) -> HydrateWalkResult:
        return HydrateWalkResult(
            status="hit",
            lifetime_is_first_trade=True,
            payload={"source": "data_api_v2", "trade_count": 0, "truncated": False},
            event_horizon_at=ts,
            pages_used=1,
        )

    async with factory() as session:
        trade = trade_row(observation_id="obs-up", trade_ts=ts)
        session.add(trade)
        session.add(
            ArchiveWalletModel(
                proxy_wallet=trade.proxy_wallet,
                known_at=datetime.now(UTC),
                wallet_hydrate_status="pending",
                lifetime_is_first_trade=None,
                payload={"source": "data_api_stub"},
                event_horizon_at=None,
            )
        )
        await session.flush()
        archive = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)
        context = ArmContext(
            session=session,
            trade=trade,
            archive=archive,
            ledger=BudgetLedger.from_settings(archive),
            fetch_hydrate=fake_walk,
        )
        assert await run_hydrate_arm(context) == "hit"
        rows = (
            (
                await session.execute(
                    select(ArchiveWalletModel)
                    .where(ArchiveWalletModel.proxy_wallet == trade.proxy_wallet)
                    .order_by(ArchiveWalletModel.known_at.desc())
                )
            )
            .scalars()
            .all()
        )
        assert rows[0].wallet_hydrate_status == "hit"
        payload = json_object(rows[0].payload)
        assert payload is not None
        assert payload["source"] == "data_api_v2"
    await engine.dispose()
