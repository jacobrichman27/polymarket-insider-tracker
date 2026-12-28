"""As-of Gamma ``negRisk`` copied onto ``trades.neg_risk``."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.enrichment_arms import run_markets_arm
from polymarket_insider_tracker.ingestor.archive.featuring import (
    catch_up_featuring_gaps,
    enqueue_after_insert,
)
from polymarket_insider_tracker.ingestor.archive.gamma_market_fields import gamma_neg_risk
from polymarket_insider_tracker.storage.models import TradeModel
from tests.ingestor.featured_enrichment_harness import (
    market_row,
    memory_factory,
    stamp,
    trade_row,
)
from tests.ingestor.test_featuring_enqueue_after_insert import observation

_ARCHIVE = ArchiveSettings(ARCHIVE_ENABLED=True, ARCHIVE_FEATURING_ENABLED=True)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"negRisk": True}, True),
        ({"negRisk": False}, False),
        ({"negRisk": "true"}, None),
        ({}, None),
        (None, None),
    ],
)
def test_only_boolean_gamma_values_are_read(raw: object, expected: bool | None) -> None:
    assert gamma_neg_risk(raw) is expected


@pytest.mark.parametrize("path", ["insert", "catch_up"])
async def test_featuring_copies_as_of_neg_risk_onto_any_fill(path: str) -> None:
    engine, factory, db = await memory_factory()
    obs = observation(size="1")
    ts = obs.event.timestamp
    market = obs.event.market_id
    try:
        async with factory() as session:
            session.add(
                market_row(
                    condition_id=market,
                    known_at=ts - timedelta(hours=1),
                    raw_market_json={"negRisk": True},
                )
            )
            session.add(
                market_row(
                    condition_id=market,
                    known_at=ts + timedelta(hours=1),
                    raw_market_json={"negRisk": False},
                )
            )
            session.add(
                trade_row(observation_id=obs.identity, trade_ts=ts, condition_id=market, size="1")
            )
            await session.commit()
        if path == "insert":
            await enqueue_after_insert(db, observation=obs, archive=_ARCHIVE)
        else:
            await catch_up_featuring_gaps(db, archive=_ARCHIVE, now=ts + timedelta(hours=2))
        async with factory() as session:
            stored = (await session.execute(select(TradeModel.neg_risk))).scalar_one()
    finally:
        await engine.dispose()
    assert stored is True


@pytest.mark.parametrize(("raw", "expected"), [({"negRisk": False}, False), ({}, None)])
async def test_markets_arm_copies_as_of_neg_risk(
    raw: dict[str, bool], expected: bool | None
) -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    try:
        async with factory() as session:
            session.add(
                market_row(
                    condition_id="cond-1", known_at=ts - timedelta(hours=1), raw_market_json=raw
                )
            )
            trade = trade_row(observation_id="o", trade_ts=ts)
            session.add(trade)
            await session.flush()
            context = ArmContext(
                session=session,
                trade=trade,
                archive=_ARCHIVE,
                ledger=BudgetLedger.from_settings(_ARCHIVE),
            )
            status = await run_markets_arm(context)
            copied = trade.neg_risk
    finally:
        await engine.dispose()
    assert status == "partial"
    assert copied is expected
