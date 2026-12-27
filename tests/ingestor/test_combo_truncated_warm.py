"""Combo and truncated-id market warm persist under the stored tape condition id."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.combo_market import truncated_token_payload
from polymarket_insider_tracker.ingestor.archive.condition_families import (
    is_combo_condition_id,
    is_truncated_ordinary_condition_id,
)
from polymarket_insider_tracker.ingestor.archive.featuring import drain_featuring_background_tasks
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.archive.outcome_repair import repair_trade_row
from polymarket_insider_tracker.ingestor.archive.workers import (
    MarketWarmCoordinator,
    build_warm_coordinator,
    catch_up_unwarmed_markets,
    warm_market_metadata,
)
from polymarket_insider_tracker.storage.models import Base, MarketVersionModel, TradeModel
from tests.test_config import env_context

COMBO_ID = "0x03ff7b78dc3483e581a0ec8491a177a9bb0000000000000000000000000000"


def _stored_token_outcomes(raw: object) -> dict[str, dict[str, object]]:
    mapped = json_object(raw)
    assert mapped is not None
    outcomes: dict[str, dict[str, object]] = {}
    for token_id, payload in mapped.items():
        nested = json_object(payload)
        assert nested is not None
        outcomes[token_id] = nested
    return outcomes


TRUNCATED_ID = "0x01641161c80efb42946c45dc96abbb9b790000000000000000000000000000"
CANONICAL_ID = "0x01641161c80efb42946c45dc96abbb9b79000000000000000000000000000000"
YES_TOKEN = "yes-token"
NO_TOKEN = "no-token"
LEG_ID = "0x01474595ed09126bf814fa17433e312a96000000000000000000000000000000"


class _SessionDb:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    @asynccontextmanager
    async def get_async_session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self._factory() as session:
            yield session


def _archive() -> ArchiveSettings:
    env = {
        "DATABASE_URL": "postgresql+psycopg://user:pass@localhost/db",
        "ARCHIVE_ENABLED": "true",
        "ARCHIVE_KNOWABILITY_MODEL_ENABLED": "false",
        "ARCHIVE_FEATURING_ENABLED": "false",
    }
    with env_context(env, clear=True):
        return ArchiveSettings()


async def _memory() -> tuple[AsyncEngine, _SessionDb, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, _SessionDb(factory), factory


def _trade(*, condition_id: str, token_id: str, wallet: str, observation_id: str) -> TradeModel:
    stamp = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    return TradeModel(
        trade_ts=stamp,
        observation_id=observation_id,
        observed_at=stamp,
        archive_start_at=stamp,
        source_id="src",
        transaction_hash=f"0x{observation_id}",
        proxy_wallet=wallet,
        condition_id=condition_id,
        token_id=token_id,
        outcome=None,
        outcome_index=999,
        side="BUY",
        price=Decimal("0.4"),
        size_shares=Decimal("10"),
        notional_usdc=Decimal("4"),
        source="api",
        neg_risk=None,
        outcome_repair_status="not_attempted",
        outcome_repaired=None,
        outcome_index_repaired=None,
        receipt_status="not_attempted",
        info_knowability_regime=None,
        knowability_label_source=None,
        raw_row_json=None,
    )


def _combo_position(wallet: str, token: str, outcome: str, index: int) -> dict[str, Any]:
    return {
        "combo_condition_id": COMBO_ID,
        "combo_position_id": token,
        "outcome_index": index,
        "outcome_label": outcome,
        "proxy_wallet": wallet,
        "legs": [
            {
                "leg_index": 0,
                "leg_condition_id": LEG_ID,
                "leg_outcome_label": "Wizards",
                "market": {
                    "title": "Spread -7.5",
                    "question": "Spread: Trail Blazers (-7.5)",
                },
            }
        ],
    }


@pytest.mark.asyncio
async def test_combo_warm_persists_yes_no_under_stored_id() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    async with factory() as session:
        session.add(
            _trade(
                condition_id=COMBO_ID,
                token_id=YES_TOKEN,
                wallet="0xyes",
                observation_id="yes",
            )
        )
        session.add(
            _trade(
                condition_id=COMBO_ID,
                token_id=NO_TOKEN,
                wallet="0xno",
                observation_id="no",
            )
        )
        await session.commit()

    async def positions(wallet: str, condition_id: str) -> list[dict[str, Any]]:
        assert condition_id == COMBO_ID
        if wallet == "0xyes":
            return [_combo_position(wallet, YES_TOKEN, "Yes", 0)]
        return [_combo_position(wallet, NO_TOKEN, "No", 1)]

    async def activity(_wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        return []

    gamma_fetches = 0

    async def gamma(_key: str) -> dict[str, object] | None:
        nonlocal gamma_fetches
        gamma_fetches += 1
        return None

    assert is_combo_condition_id(COMBO_ID)
    assert await warm_market_metadata(
        db,
        condition_id=COMBO_ID,
        archive=archive,
        fetch_market=gamma,
        fetch_combo_positions_rows=positions,
        fetch_combo_activity_rows=activity,
        token_id=YES_TOKEN,
    )
    assert gamma_fetches == 0
    async with factory() as session:
        row = (await session.execute(select(MarketVersionModel))).scalar_one()
    assert row.condition_id == COMBO_ID
    assert row.source_version == "combo"
    assert row.info_knowability_regime == "unknown"
    outcomes = _stored_token_outcomes(row.token_outcomes)
    assert outcomes[YES_TOKEN]["outcome"] == "Yes"
    assert outcomes[NO_TOKEN]["outcome"] == "No"
    assert "Spread: Trail Blazers (-7.5)" in (row.question or "")
    async with factory() as session:
        pending = (
            await session.execute(select(TradeModel).where(TradeModel.observation_id == "yes"))
        ).scalar_one()
        decision = await repair_trade_row(
            session,
            trade_ts=pending.trade_ts,
            observation_id="yes",
            observed_at=pending.observed_at,
            condition_id=COMBO_ID,
            token_id=YES_TOKEN,
            outcome=None,
            outcome_index=999,
            repair_enabled_at=pending.observed_at,
            raw_row_json=None,
        )
        await session.commit()
        repaired = (
            await session.execute(select(TradeModel).where(TradeModel.observation_id == "yes"))
        ).scalar_one()
    assert decision is not None
    assert decision.status == "ok"
    assert repaired.outcome_repair_status == "ok"
    assert repaired.outcome_repaired == "Yes"
    await drain_featuring_background_tasks()
    await engine.dispose()


@pytest.mark.asyncio
async def test_combo_activity_fallback_uses_other_wallet_positions() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    async with factory() as session:
        session.add(
            _trade(
                condition_id=COMBO_ID,
                token_id=YES_TOKEN,
                wallet="0xgone",
                observation_id="gone",
            )
        )
        session.add(
            _trade(
                condition_id=COMBO_ID,
                token_id=NO_TOKEN,
                wallet="0xhold",
                observation_id="hold",
            )
        )
        await session.commit()

    async def positions(wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        if wallet == "0xhold":
            return [_combo_position(wallet, NO_TOKEN, "No", 1)]
        return []

    async def activity(wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        if wallet != "0xgone":
            return []
        row = _combo_position(wallet, YES_TOKEN, "Yes", 0)
        row.pop("outcome_index")
        row.pop("outcome_label")
        return [row]

    async def gamma(_key: str) -> dict[str, object] | None:
        return None

    assert await warm_market_metadata(
        db,
        condition_id=COMBO_ID,
        archive=archive,
        fetch_market=gamma,
        fetch_combo_positions_rows=positions,
        fetch_combo_activity_rows=activity,
        token_id=YES_TOKEN,
    )
    async with factory() as session:
        row = (await session.execute(select(MarketVersionModel))).scalar_one()
    assert NO_TOKEN in _stored_token_outcomes(row.token_outcomes)
    await drain_featuring_background_tasks()
    await engine.dispose()


@pytest.mark.asyncio
async def test_combo_infers_exited_opposite_token_from_adjacent_pair() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    yes = "1000"
    no = "1001"
    async with factory() as session:
        session.add(
            _trade(condition_id=COMBO_ID, token_id=yes, wallet="0xhold", observation_id="hold")
        )
        session.add(
            _trade(condition_id=COMBO_ID, token_id=no, wallet="0xgone", observation_id="gone")
        )
        await session.commit()

    async def positions(wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        if wallet == "0xhold":
            return [_combo_position(wallet, yes, "Yes", 0)]
        return []

    async def activity(wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        if wallet != "0xgone":
            return []
        row = _combo_position(wallet, no, "No", 1)
        row.pop("outcome_index")
        row.pop("outcome_label")
        return [row]

    async def gamma(_key: str) -> dict[str, object] | None:
        return None

    assert await warm_market_metadata(
        db,
        condition_id=COMBO_ID,
        archive=archive,
        fetch_market=gamma,
        fetch_combo_positions_rows=positions,
        fetch_combo_activity_rows=activity,
        token_id=no,
    )
    async with factory() as session:
        row = (await session.execute(select(MarketVersionModel))).scalar_one()
    outcomes = _stored_token_outcomes(row.token_outcomes)
    assert outcomes[yes] == {"outcome": "Yes", "outcome_index": 0}
    assert outcomes[no] == {"outcome": "No", "outcome_index": 1}
    await drain_featuring_background_tasks()
    await engine.dispose()


@pytest.mark.asyncio
async def test_truncated_warm_uses_v2_tokens_and_keeps_stored_id() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    rows = [
        {
            "condition_id": CANONICAL_ID,
            "token_id": "t0",
            "outcome": "Yes",
            "outcome_index": 0,
            "title": "Bitcoin above 100k?",
        },
        {
            "condition_id": CANONICAL_ID,
            "token_id": "t1",
            "outcome": "No",
            "outcome_index": 1,
            "title": "Bitcoin above 100k?",
        },
    ]

    async def tokens(condition_id: str) -> list[dict[str, Any]]:
        assert condition_id == TRUNCATED_ID
        return rows

    async def gamma(_key: str) -> dict[str, object] | None:
        return None

    assert is_truncated_ordinary_condition_id(TRUNCATED_ID)
    parsed = truncated_token_payload(rows)
    assert parsed is not None
    assert await warm_market_metadata(
        db,
        condition_id=TRUNCATED_ID,
        archive=archive,
        fetch_market=gamma,
        fetch_token_rows=tokens,
        token_id="t0",
    )
    async with factory() as session:
        stored = (await session.execute(select(MarketVersionModel))).scalars().all()
    assert len(stored) == 1
    assert stored[0].condition_id == TRUNCATED_ID
    assert stored[0].source_version == "v2_tokens"
    assert _stored_token_outcomes(stored[0].token_outcomes)["t0"]["outcome"] == "Yes"
    await engine.dispose()


@pytest.mark.asyncio
async def test_catchup_prefers_newest_ordinary_over_combo_pool() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    older = datetime(2026, 12, 26, 17, 0, tzinfo=UTC)
    newer = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    ordinary = "0x" + ("ab" * 32)
    async with factory() as session:
        combo = _trade(
            condition_id=COMBO_ID,
            token_id=YES_TOKEN,
            wallet="0xyes",
            observation_id="combo",
        )
        combo.trade_ts = newer
        combo.observed_at = newer
        market = _trade(
            condition_id=ordinary,
            token_id="ord",
            wallet="0xord",
            observation_id="ord",
        )
        market.trade_ts = older
        market.observed_at = older
        session.add_all([combo, market])
        await session.commit()

    seen: list[str] = []

    async def gamma(condition_id: str) -> dict[str, object]:
        seen.append(condition_id)
        return {
            "conditionId": condition_id,
            "question": "ordinary?",
            "outcomes": '["Yes", "No"]',
            "clobTokenIds": '["ord", "ord-no"]',
        }

    async def positions(wallet: str, condition_id: str) -> list[dict[str, Any]]:
        seen.append(condition_id)
        return [_combo_position(wallet, YES_TOKEN, "Yes", 0)]

    async def activity(_wallet: str, _condition_id: str) -> list[dict[str, Any]]:
        return []

    warmed = await catch_up_unwarmed_markets(
        db,
        archive=archive,
        coordinator=build_warm_coordinator(archive),
        limit=1,
        fetch_market=gamma,
        fetch_combo_positions_rows=positions,
        fetch_combo_activity_rows=activity,
    )
    assert warmed >= 1
    assert ordinary in seen
    await drain_featuring_background_tasks()
    await engine.dispose()


@pytest.mark.asyncio
async def test_ordinary_gamma_miss_falls_back_to_v2_tokens() -> None:
    engine, db, factory = await _memory()
    archive = _archive()
    ordinary = "0x0274fa41b3f1775e57c35ca75f459c638d000300000000000000000000000200"
    rows = [
        {
            "condition_id": ordinary,
            "token_id": "liv-yes",
            "outcome": "Yes",
            "outcome_index": 0,
            "title": "Will Liverpool FC win on 2026-12-26?",
        },
        {
            "condition_id": ordinary,
            "token_id": "liv-no",
            "outcome": "No",
            "outcome_index": 1,
            "title": "Will Liverpool FC win on 2026-12-26?",
        },
    ]

    async def gamma(_key: str) -> dict[str, object] | None:
        return None

    async def tokens(condition_id: str) -> list[dict[str, Any]]:
        assert condition_id == ordinary
        return rows

    assert await warm_market_metadata(
        db,
        condition_id=ordinary,
        archive=archive,
        fetch_market=gamma,
        fetch_token_rows=tokens,
        token_id="liv-yes",
    )
    async with factory() as session:
        stored = (await session.execute(select(MarketVersionModel))).scalar_one()
    assert stored.source_version == "v2_tokens"
    assert _stored_token_outcomes(stored.token_outcomes)["liv-yes"]["outcome"] == "Yes"
    await engine.dispose()


def test_miss_cooldown_blocks_immediate_retry() -> None:
    archive = _archive()
    coordinator = MarketWarmCoordinator(budget=build_warm_coordinator(archive).budget)
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    assert coordinator.try_begin("c1", now=now)
    coordinator.finish("c1", kept=False, now=now)
    assert coordinator.try_begin("c1", now=now) is False
    later = datetime(2026, 12, 26, 18, 6, tzinfo=UTC)
    assert coordinator.try_begin("c1", now=later) is True


def test_combo_miss_cooldown_retries_sooner_than_ordinary() -> None:
    archive = _archive()
    coordinator = MarketWarmCoordinator(budget=build_warm_coordinator(archive).budget)
    now = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)
    assert coordinator.try_begin(COMBO_ID, now=now)
    coordinator.finish(COMBO_ID, kept=False, now=now)
    soon = datetime(2026, 12, 26, 18, 0, 31, tzinfo=UTC)
    assert coordinator.try_begin(COMBO_ID, now=soon) is True
