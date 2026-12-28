"""Background markets / repair / knowability workers (non-blocking)."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol, cast

import httpx
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.archive_defaults import (
    DEFAULT_CATCHUP_COMBO_LIMIT,
    DEFAULT_CATCHUP_ORDINARY_LIMIT,
    DEFAULT_CATCHUP_TRUNCATED_LIMIT,
    DEFAULT_COMBO_MARKET_WARM_MISS_COOLDOWN_SECONDS,
    DEFAULT_MARKET_WARM_MISS_COOLDOWN_SECONDS,
    DEFAULT_OUTCOME_REPAIR_BATCH_SIZE,
)
from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.constants import LABEL_SOURCE_UNKNOWN, REGIME_UNKNOWN
from polymarket_insider_tracker.ingestor.archive.combo_market import (
    load_combo_market,
    truncated_token_payload,
)
from polymarket_insider_tracker.ingestor.archive.condition_families import (
    COMBO_CONDITION_PREFIX,
    SHORT_CONDITION_LENGTH,
    is_combo_condition_id,
    is_truncated_ordinary_condition_id,
)
from polymarket_insider_tracker.ingestor.archive.decisions_client import (
    BudgetGate,
    HttpxDecisionsClient,
    NullDecisionsClient,
)
from polymarket_insider_tracker.ingestor.archive.gamma_market_fields import gamma_series_slug
from polymarket_insider_tracker.ingestor.archive.knowability import (
    KNOWABILITY_POLICY_VERSION,
    classify_market,
)
from polymarket_insider_tracker.ingestor.archive.markets import (
    MarketSnapshot,
    append_market_version,
    parse_token_outcomes,
)
from polymarket_insider_tracker.ingestor.archive.outcome_repair import repair_trade_row
from polymarket_insider_tracker.ingestor.archive.public_v2 import (
    JsonRowsFetch,
    TokenRowsFetch,
    fetch_combo_activity,
    fetch_combo_positions,
    fetch_condition_tokens,
)
from polymarket_insider_tracker.ingestor.archive.repair_kpi import (
    OutcomeRepairHealthSignals,
    compute_kpi,
)
from polymarket_insider_tracker.ingestor.archive.state import ensure_repair_cutover
from polymarket_insider_tracker.ingestor.gamma_client import DEFAULT_HOST
from polymarket_insider_tracker.redaction import redact_exception_message
from polymarket_insider_tracker.storage.models import MarketVersionModel, TradeModel
from polymarket_insider_tracker.storage.repos import MarketsRepository, TradeArchiveRepository


def _empty_enrichment_tasks() -> list[asyncio.Task[None]]:
    return []


def _empty_closers() -> list[object]:
    return []


def _market_version_created(
    before: MarketVersionModel | None, written: MarketSnapshot | None
) -> bool:
    if written is None:
        return False
    if before is None:
        return True
    return written.known_at != before.known_at


logger = logging.getLogger(__name__)

GammaFetch = Callable[[str], Awaitable[dict[str, Any] | None]]


@dataclass(frozen=True)
class WarmPayload:
    """Fetched market metadata ready to persist under the stored tape condition id."""

    raw: dict[str, Any]
    outcomes: dict[str, Any]
    source_version: str
    question: str | None
    series_slug: str | None
    classify: bool
    leg_condition_ids: tuple[str, ...] = ()


class SessionFactory(Protocol):
    def get_async_session(self) -> AbstractAsyncContextManager[AsyncSession]: ...


@dataclass
class MarketWarmCoordinator:
    """Process-scoped Decisions budget + market-grain warm dedupe (never per fill)."""

    budget: BudgetGate
    _in_flight: set[str] = field(default_factory=lambda: set[str]())
    _done: set[str] = field(default_factory=lambda: set[str]())
    _miss_until: dict[str, datetime] = field(default_factory=lambda: dict[str, datetime]())

    def try_begin(self, condition_id: str, *, now: datetime | None = None) -> bool:
        if condition_id in self._done or condition_id in self._in_flight:
            return False
        stamp = now if now is not None else datetime.now(UTC)
        until = self._miss_until.get(condition_id)
        if until is not None and stamp < until:
            return False
        self._in_flight.add(condition_id)
        return True

    def finish(self, condition_id: str, *, kept: bool, now: datetime | None = None) -> None:
        self._in_flight.discard(condition_id)
        if kept:
            self._done.add(condition_id)
            self._miss_until.pop(condition_id, None)
            return
        stamp = now if now is not None else datetime.now(UTC)
        cooldown = timedelta(seconds=_miss_cooldown_seconds(condition_id))
        self._miss_until[condition_id] = stamp + cooldown


def _miss_cooldown_seconds(condition_id: str) -> int:
    if is_combo_condition_id(condition_id):
        return DEFAULT_COMBO_MARKET_WARM_MISS_COOLDOWN_SECONDS
    return DEFAULT_MARKET_WARM_MISS_COOLDOWN_SECONDS


@dataclass
class ArchiveWorkerHandles:
    repair_task: asyncio.Task[None] | None = None
    enrichment_task: asyncio.Task[None] | None = None
    enrichment_tasks: list[asyncio.Task[None]] = field(default_factory=_empty_enrichment_tasks)
    catchup_task: asyncio.Task[None] | None = None
    partition_task: asyncio.Task[None] | None = None
    stop_event: asyncio.Event | None = None
    warm: MarketWarmCoordinator | None = None
    closers: list[object] = field(default_factory=_empty_closers)


def build_warm_coordinator(archive: ArchiveSettings) -> MarketWarmCoordinator:
    return MarketWarmCoordinator(
        budget=BudgetGate(max_calls_per_day=archive.knowability_model_max_calls_per_day)
    )


async def fetch_gamma_market(condition_id: str) -> dict[str, Any] | None:
    return await _fetch_gamma_markets({"condition_ids": condition_id})


async def fetch_gamma_market_by_token(token_id: str) -> dict[str, Any] | None:
    return await _fetch_gamma_markets({"clob_token_ids": token_id})


async def _fetch_gamma_markets(params: dict[str, str]) -> dict[str, Any] | None:
    url = f"{DEFAULT_HOST}/markets"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.warning("gamma market fetch failed: %s", redact_exception_message(exc))
        return None
    return first_market(body)


def first_market(body: object) -> dict[str, object] | None:
    """Gamma ``GET /markets?condition_ids=…`` returns a JSON array of markets."""
    from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object

    items = json_array(body)
    if items is None or not items:
        return None
    return json_object(items[0])


async def _current_policy_market(
    db_manager: SessionFactory, condition_id: str
) -> MarketVersionModel | None:
    # Legacy v1/v2 stamps are history only; re-warm/classify under current policy.
    async with db_manager.get_async_session() as session:
        return await MarketsRepository(session).latest(
            condition_id, policy_version=KNOWABILITY_POLICY_VERSION
        )


async def _persist_warm(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    payload: WarmPayload,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator,
) -> None:
    question = payload.question
    series_slug = payload.series_slug
    category = _str_field(payload.raw, "category")
    classification = await _warm_classification(
        db_manager,
        payload=payload,
        question=question,
        series_slug=series_slug,
        category=category,
        archive=archive,
        coordinator=coordinator,
    )
    async with db_manager.get_async_session() as session:
        before = await MarketsRepository(session).latest(condition_id)
        written = await append_market_version(
            session,
            condition_id=condition_id,
            token_outcomes=payload.outcomes,
            question=question,
            series_slug=series_slug,
            info_knowability_regime=classification[0],
            knowable_from=None,
            knowability_label_source=classification[1],
            knowability_policy_version=classification[2],
            knowability_confidence=classification[3],
            knowability_model_version=classification[4],
            source_version=payload.source_version,
            raw_market_json=payload.raw,
        )
        created = _market_version_created(before, written)
        if created:
            await TradeArchiveRepository(session).requeue_unrepaired_for_condition(
                condition_id=condition_id
            )
        await session.commit()
    _schedule_featuring_backfill(db_manager, condition_id, classification[0], archive)


async def _warm_classification(
    db_manager: SessionFactory,
    *,
    payload: WarmPayload,
    question: str | None,
    series_slug: str | None,
    category: str | None,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator,
) -> tuple[str, str, str, float | None, str | None]:
    if not payload.classify:
        return REGIME_UNKNOWN, LABEL_SOURCE_UNKNOWN, KNOWABILITY_POLICY_VERSION, None, None
    decisions = _decisions_client(archive, budget=coordinator.budget)
    budget = decisions.budget if isinstance(decisions, HttpxDecisionsClient) else None
    async with db_manager.get_async_session() as session:
        classified = await classify_market(
            session,
            question=question,
            series_slug=series_slug,
            category=category,
            market_json=payload.raw,
            decisions=decisions,
            model_enabled=archive.knowability_model_effectively_enabled,
            budget=budget,
        )
        await session.commit()
    return (
        classified.regime,
        classified.label_source,
        classified.policy_version,
        classified.confidence,
        classified.model_version,
    )


def _schedule_featuring_backfill(
    db_manager: SessionFactory,
    condition_id: str,
    regime: str,
    archive: ArchiveSettings,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.featuring import (
        schedule_regime_upgrade_backfill,
        should_run_featuring_workers,
    )

    if not should_run_featuring_workers(archive):
        return
    schedule_regime_upgrade_backfill(
        asyncio.get_running_loop(),
        db_manager,
        condition_id=condition_id,
        new_regime=regime,
        archive=archive,
    )


async def _warm_payload(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    token_id: str | None,
    fetch_market: GammaFetch | None,
    fetch_market_by_token: GammaFetch | None,
    fetch_combo_positions_rows: JsonRowsFetch | None,
    fetch_combo_activity_rows: JsonRowsFetch | None,
    fetch_token_rows: TokenRowsFetch | None,
) -> WarmPayload | None:
    if is_combo_condition_id(condition_id):
        return await _warm_combo_payload(
            db_manager,
            condition_id=condition_id,
            fetch_combo_positions_rows=fetch_combo_positions_rows,
            fetch_combo_activity_rows=fetch_combo_activity_rows,
        )
    if is_truncated_ordinary_condition_id(condition_id):
        return await _warm_truncated_payload(
            condition_id,
            fetch_token_rows=fetch_token_rows,
        )
    return await _warm_ordinary_payload(
        db_manager,
        condition_id=condition_id,
        token_id=token_id,
        fetch_market=fetch_market,
        fetch_market_by_token=fetch_market_by_token,
        fetch_token_rows=fetch_token_rows,
    )


async def _warm_ordinary_payload(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    token_id: str | None,
    fetch_market: GammaFetch | None,
    fetch_market_by_token: GammaFetch | None,
    fetch_token_rows: TokenRowsFetch | None,
) -> WarmPayload | None:
    payload = await _fetch_warm_gamma(condition_id, fetch_market or fetch_gamma_market)
    if payload is None:
        payload = await _ordinary_gamma_token_payload(
            db_manager,
            condition_id=condition_id,
            token_id=token_id,
            fetch_market=fetch_market,
            fetch_market_by_token=fetch_market_by_token,
        )
    if payload is not None:
        raw, outcomes = payload
        return WarmPayload(
            raw=raw,
            outcomes=outcomes,
            source_version="gamma",
            question=_str_field(raw, "question"),
            series_slug=gamma_series_slug(raw),
            classify=True,
        )
    if fetch_token_rows is None and fetch_market is not None:
        return None
    return await _warm_truncated_payload(condition_id, fetch_token_rows=fetch_token_rows)


async def _ordinary_gamma_token_payload(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    token_id: str | None,
    fetch_market: GammaFetch | None,
    fetch_market_by_token: GammaFetch | None,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    token = token_id or await _token_for_condition(db_manager, condition_id)
    fetcher = _token_fetcher(fetch_market, fetch_market_by_token)
    if token is None or fetcher is None:
        return None
    return await _fetch_warm_gamma(token, fetcher)


async def _warm_combo_payload(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    fetch_combo_positions_rows: JsonRowsFetch | None,
    fetch_combo_activity_rows: JsonRowsFetch | None,
) -> WarmPayload | None:
    wallets, tape_tokens = await _combo_tape_wallets(db_manager, condition_id)
    loaded = await load_combo_market(
        condition_id=condition_id,
        wallets=wallets,
        tape_tokens=tape_tokens,
        fetch_positions=fetch_combo_positions_rows or fetch_combo_positions,
        fetch_activity=fetch_combo_activity_rows or fetch_combo_activity,
    )
    if loaded is None:
        return None
    return WarmPayload(
        raw=loaded.raw,
        outcomes=loaded.outcomes,
        source_version="combo",
        question=loaded.question,
        series_slug=None,
        classify=False,
        leg_condition_ids=loaded.leg_condition_ids,
    )


async def _warm_truncated_payload(
    condition_id: str,
    *,
    fetch_token_rows: TokenRowsFetch | None,
) -> WarmPayload | None:
    fetcher = fetch_token_rows or fetch_condition_tokens
    rows = await fetcher(condition_id)
    parsed = truncated_token_payload(rows)
    if parsed is None:
        return None
    raw, outcomes = parsed
    return WarmPayload(
        raw=raw,
        outcomes=outcomes,
        source_version="v2_tokens",
        question=_str_field(raw, "question"),
        series_slug=None,
        classify=True,
    )


async def _combo_tape_wallets(
    db_manager: SessionFactory, condition_id: str
) -> tuple[list[tuple[str, str]], list[str]]:
    async with db_manager.get_async_session() as session:
        result = await session.execute(
            select(TradeModel.proxy_wallet, TradeModel.token_id, TradeModel.trade_ts)
            .where(TradeModel.condition_id == condition_id)
            .order_by(TradeModel.trade_ts.desc())
            .limit(80)
        )
        rows = result.all()
    wallets: list[tuple[str, str]] = []
    tokens: list[str] = []
    seen_wallets: set[str] = set()
    for wallet, token_id, _trade_ts in rows:
        token = str(token_id)
        if token not in tokens:
            tokens.append(token)
        key = str(wallet)
        if key in seen_wallets:
            continue
        seen_wallets.add(key)
        wallets.append((key, token))
    return wallets, tokens


def _token_fetcher(
    fetch_market: GammaFetch | None, fetch_market_by_token: GammaFetch | None
) -> GammaFetch | None:
    if fetch_market_by_token is not None:
        return fetch_market_by_token
    if fetch_market is not None:
        return None
    return fetch_gamma_market_by_token


async def _token_for_condition(db_manager: SessionFactory, condition_id: str) -> str | None:
    async with db_manager.get_async_session() as session:
        result = await session.execute(
            select(TradeModel.token_id).where(TradeModel.condition_id == condition_id).limit(1)
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None


async def _fetch_warm_gamma(
    key: str, fetcher: GammaFetch
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    raw = await fetcher(key)
    if raw is None:
        return None
    outcomes = parse_token_outcomes(raw)
    if not outcomes:
        return None
    return raw, outcomes


async def warm_market_metadata(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator | None = None,
    fetch_market: GammaFetch | None = None,
    token_id: str | None = None,
    fetch_market_by_token: GammaFetch | None = None,
    fetch_combo_positions_rows: JsonRowsFetch | None = None,
    fetch_combo_activity_rows: JsonRowsFetch | None = None,
    fetch_token_rows: TokenRowsFetch | None = None,
) -> bool:
    """Fetch market metadata once per stored condition id. Returns True when warmed."""
    if not archive.enabled:
        return False
    if await _reuse_warmed_market(db_manager, condition_id, archive, token_id=token_id):
        return True
    warm = coordinator if coordinator is not None else build_warm_coordinator(archive)
    payload = await _warm_payload(
        db_manager,
        condition_id=condition_id,
        token_id=token_id,
        fetch_market=fetch_market,
        fetch_market_by_token=fetch_market_by_token,
        fetch_combo_positions_rows=fetch_combo_positions_rows,
        fetch_combo_activity_rows=fetch_combo_activity_rows,
        fetch_token_rows=fetch_token_rows,
    )
    if payload is None:
        return False
    try:
        await _persist_warm(
            db_manager,
            condition_id=condition_id,
            payload=payload,
            archive=archive,
            coordinator=warm,
        )
    except Exception as exc:
        logger.warning("markets warm failed: %s", redact_exception_message(exc))
        return False
    _schedule_combo_leg_warms(
        db_manager,
        archive=archive,
        coordinator=warm,
        payload=payload,
        fetch_market=fetch_market,
        fetch_token_rows=fetch_token_rows,
    )
    return True


async def _reuse_warmed_market(
    db_manager: SessionFactory,
    condition_id: str,
    archive: ArchiveSettings,
    *,
    token_id: str | None,
) -> bool:
    existing = await _current_policy_market(db_manager, condition_id)
    if existing is None:
        return False
    if token_id is not None and not _market_maps_token(existing.token_outcomes, token_id):
        return False
    regime = existing.info_knowability_regime or ""
    _schedule_featuring_backfill(db_manager, condition_id, regime, archive)
    return True


def _market_maps_token(token_outcomes: object, token_id: str) -> bool:
    if not isinstance(token_outcomes, dict):
        return False
    return token_id in token_outcomes


def _schedule_combo_leg_warms(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator,
    payload: WarmPayload,
    fetch_market: GammaFetch | None,
    fetch_token_rows: TokenRowsFetch | None,
) -> None:
    if not payload.leg_condition_ids:
        return
    loop = asyncio.get_running_loop()
    for leg_id in payload.leg_condition_ids:
        if is_combo_condition_id(leg_id):
            continue
        schedule_market_warm(
            loop,
            db_manager,
            condition_id=leg_id,
            archive=archive,
            coordinator=coordinator,
            fetch_market=fetch_market,
            fetch_token_rows=fetch_token_rows,
        )


async def _run_scheduled_warm(
    db_manager: SessionFactory,
    *,
    condition_id: str,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator,
    fetch_market: GammaFetch | None,
    token_id: str | None,
    fetch_token_rows: TokenRowsFetch | None,
) -> None:
    kept = False
    try:
        kept = await warm_market_metadata(
            db_manager,
            condition_id=condition_id,
            archive=archive,
            coordinator=coordinator,
            fetch_market=fetch_market,
            token_id=token_id,
            fetch_token_rows=fetch_token_rows,
        )
    finally:
        coordinator.finish(condition_id, kept=kept)


def schedule_market_warm(
    loop: asyncio.AbstractEventLoop,
    db_manager: SessionFactory,
    *,
    condition_id: str,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator | None = None,
    fetch_market: GammaFetch | None = None,
    token_id: str | None = None,
    fetch_token_rows: TokenRowsFetch | None = None,
) -> None:
    """Fire-and-forget warm at market grain; never awaited on the insert hot path."""
    if not archive.enabled:
        return
    warm = coordinator if coordinator is not None else build_warm_coordinator(archive)
    if not warm.try_begin(condition_id):
        return
    from polymarket_insider_tracker.ingestor.archive.featuring import track_background_task

    track_background_task(
        loop.create_task(
            _run_scheduled_warm(
                db_manager,
                condition_id=condition_id,
                archive=archive,
                coordinator=warm,
                fetch_market=fetch_market,
                token_id=token_id,
                fetch_token_rows=fetch_token_rows,
            )
        )
    )


def _decisions_client(
    archive: ArchiveSettings, *, budget: BudgetGate
) -> HttpxDecisionsClient | NullDecisionsClient:
    if not archive.knowability_model_effectively_enabled:
        return NullDecisionsClient()
    key = archive.knowability_model_api_key
    assert key is not None
    return HttpxDecisionsClient(
        api_key=key.get_secret_value(),
        budget=budget,
    )


def _str_field(raw: dict[str, Any], name: str) -> str | None:
    value = raw.get(name)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


async def ensure_cutover_if_repair_on(
    db_manager: SessionFactory, *, source_id: str, archive: ArchiveSettings
) -> datetime | None:
    if not archive.outcome_repair_effectively_enabled:
        return None
    async with db_manager.get_async_session() as session:
        state = await ensure_repair_cutover(session, source_id=source_id)
        await session.commit()
        return state.repair_enabled_at


async def refresh_repair_kpi(
    db_manager: SessionFactory,
    *,
    source_id: str,
    archive: ArchiveSettings,
    health: OutcomeRepairHealthSignals,
    now: datetime | None = None,
) -> None:
    """Load thin post-cutover counts and publish lag / unrepaired KPI signals."""
    if not archive.outcome_repair_effectively_enabled:
        return
    stamp = now if now is not None else datetime.now(UTC)
    async with db_manager.get_async_session() as session:
        state = await TradeArchiveRepository(session).get_collector_state(source_id)
        if state is None or state.repair_enabled_at is None:
            return
        counts = await TradeArchiveRepository(session).count_outcome_repair_kpi(
            cutover=state.repair_enabled_at,
            now=stamp,
            lag_seconds=archive.outcome_repair_lag_seconds,
        )
    health.update(
        compute_kpi(
            thin_post_cutover=counts.thin_post_cutover,
            not_attempted_past_lag=counts.not_attempted_past_lag,
            unrepaired=counts.unrepaired,
            unrepaired_max_ratio=archive.outcome_repair_unrepaired_max_ratio,
        )
    )


async def run_repair_pass(
    db_manager: SessionFactory,
    *,
    source_id: str,
    archive: ArchiveSettings,
    health: OutcomeRepairHealthSignals | None = None,
    limit: int = DEFAULT_OUTCOME_REPAIR_BATCH_SIZE,
) -> int:
    """Repair a batch of post-cutover not_attempted rows. Returns count attempted."""
    if not archive.outcome_repair_effectively_enabled:
        return 0
    cutover = await ensure_cutover_if_repair_on(db_manager, source_id=source_id, archive=archive)
    if cutover is None:
        return 0
    await _requeue_mapped_unrepaired(db_manager, cutover=cutover, limit=limit)
    rows = await _load_pending_repairs(db_manager, cutover=cutover, limit=limit)
    for row in rows:
        await _repair_one(db_manager, row=row, cutover=cutover)
    if health is not None:
        await refresh_repair_kpi(db_manager, source_id=source_id, archive=archive, health=health)
    return len(rows)


async def _requeue_mapped_unrepaired(
    db_manager: SessionFactory, *, cutover: datetime, limit: int
) -> None:
    async with db_manager.get_async_session() as session:
        await TradeArchiveRepository(session).requeue_unrepaired_with_market(
            cutover=cutover, limit=limit
        )
        await session.commit()


async def _load_pending_repairs(
    db_manager: SessionFactory, *, cutover: datetime, limit: int
) -> list[TradeModel]:
    market_ready = exists().where(MarketVersionModel.condition_id == TradeModel.condition_id)
    async with db_manager.get_async_session() as session:
        result = await session.execute(
            select(TradeModel)
            .where(TradeModel.observed_at >= cutover)
            .where(TradeModel.outcome_repair_status == "not_attempted")
            .where(market_ready)
            .order_by(TradeModel.observed_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())


async def _repair_one(db_manager: SessionFactory, *, row: TradeModel, cutover: datetime) -> None:
    try:
        async with db_manager.get_async_session() as session:
            await repair_trade_row(
                session,
                trade_ts=row.trade_ts,
                observation_id=row.observation_id,
                observed_at=row.observed_at,
                condition_id=row.condition_id,
                token_id=row.token_id,
                outcome=row.outcome,
                outcome_index=row.outcome_index,
                repair_enabled_at=cutover,
                raw_row_json=row.raw_row_json,
            )
            await session.commit()
    except Exception as exc:
        logger.warning("outcome repair failed: %s", redact_exception_message(exc))


async def repair_loop(
    db_manager: SessionFactory,
    *,
    source_id: str,
    archive: ArchiveSettings,
    stop_event: asyncio.Event,
    health: OutcomeRepairHealthSignals,
    interval_seconds: float = 5.0,
) -> None:
    while not stop_event.is_set():
        attempted = await _repair_loop_pass(
            db_manager, source_id=source_id, archive=archive, health=health
        )
        await _wait_repair_interval(stop_event, interval_seconds, attempted=attempted)


async def _repair_loop_pass(
    db_manager: SessionFactory,
    *,
    source_id: str,
    archive: ArchiveSettings,
    health: OutcomeRepairHealthSignals,
) -> int:
    try:
        return await run_repair_pass(
            db_manager, source_id=source_id, archive=archive, health=health
        )
    except Exception as exc:
        logger.warning("repair loop error: %s", redact_exception_message(exc))
        return 0


async def _wait_repair_interval(
    stop_event: asyncio.Event, interval_seconds: float, *, attempted: int
) -> None:
    if attempted >= DEFAULT_OUTCOME_REPAIR_BATCH_SIZE:
        await asyncio.sleep(0)
        return
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
    except TimeoutError:
        return


def start_archive_workers(
    db_manager: SessionFactory,
    *,
    source_id: str,
    archive: ArchiveSettings,
    warm: MarketWarmCoordinator | None = None,
    repair_health: OutcomeRepairHealthSignals | None = None,
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None = None,
    polygon_rpc_url: str | None = None,
    polygon_fallback_rpc_url: str | None = None,
) -> ArchiveWorkerHandles:
    coord = warm if warm is not None else build_warm_coordinator(archive)
    handles = ArchiveWorkerHandles(stop_event=asyncio.Event(), warm=coord)
    assert handles.stop_event is not None
    _maybe_start_repair(handles, db_manager, source_id, archive, repair_health)
    _maybe_start_enrichment(
        handles,
        db_manager,
        archive,
        receipt_fetcher=receipt_fetcher,
        polygon_rpc_url=polygon_rpc_url,
        polygon_fallback_rpc_url=polygon_fallback_rpc_url,
    )
    _maybe_start_partition_maintainer(handles, db_manager, archive)
    _maybe_start_featuring_catchup(handles, db_manager, archive)
    if receipt_fetcher is not None:
        handles.closers.append(receipt_fetcher)
    return handles


def _maybe_start_repair(
    handles: ArchiveWorkerHandles,
    db_manager: SessionFactory,
    source_id: str,
    archive: ArchiveSettings,
    repair_health: OutcomeRepairHealthSignals | None,
) -> None:
    if not archive.outcome_repair_effectively_enabled:
        return
    health = repair_health if repair_health is not None else OutcomeRepairHealthSignals()
    assert handles.stop_event is not None
    handles.repair_task = asyncio.create_task(
        repair_loop(
            db_manager,
            source_id=source_id,
            archive=archive,
            stop_event=handles.stop_event,
            health=health,
        )
    )


def _maybe_start_enrichment(
    handles: ArchiveWorkerHandles,
    db_manager: SessionFactory,
    archive: ArchiveSettings,
    *,
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None = None,
    polygon_rpc_url: str | None = None,
    polygon_fallback_rpc_url: str | None = None,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.featuring import should_run_featuring_workers

    if not should_run_featuring_workers(archive):
        return
    assert handles.stop_event is not None
    workers = max(1, int(archive.enrichment_concurrency))
    handles.enrichment_tasks = [
        asyncio.create_task(
            enrichment_loop(
                db_manager,
                archive=archive,
                stop_event=handles.stop_event,
                receipt_fetcher=receipt_fetcher,
                polygon_rpc_url=polygon_rpc_url,
                polygon_fallback_rpc_url=polygon_fallback_rpc_url,
                closers=handles.closers,
            ),
            name=f"enrichment-{index}",
        )
        for index in range(workers)
    ]
    handles.enrichment_task = handles.enrichment_tasks[0]


def _maybe_start_partition_maintainer(
    handles: ArchiveWorkerHandles,
    db_manager: SessionFactory,
    archive: ArchiveSettings,
) -> None:
    if not archive.enabled:
        return
    assert handles.stop_event is not None
    handles.partition_task = asyncio.create_task(
        partition_maintainer_loop(db_manager, stop_event=handles.stop_event)
    )


def _maybe_start_featuring_catchup(
    handles: ArchiveWorkerHandles,
    db_manager: SessionFactory,
    archive: ArchiveSettings,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.featuring import should_run_featuring_workers

    if not should_run_featuring_workers(archive):
        return
    assert handles.stop_event is not None
    handles.catchup_task = asyncio.create_task(
        featuring_catchup_loop(
            db_manager,
            archive=archive,
            stop_event=handles.stop_event,
            coordinator=handles.warm,
        )
    )


async def partition_maintainer_loop(
    db_manager: SessionFactory,
    *,
    stop_event: asyncio.Event,
    interval_seconds: float = 3600.0,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.tape_partitions import ensure_tape_partitions

    while not stop_event.is_set():
        try:
            async with db_manager.get_async_session() as session:
                await ensure_tape_partitions(session)
                await session.commit()
        except Exception as exc:
            logger.warning("tape partition maintain failed: %s", redact_exception_message(exc))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue


async def featuring_catchup_loop(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    stop_event: asyncio.Event,
    interval_seconds: float = 30.0,
    coordinator: MarketWarmCoordinator | None = None,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.enrichment_retirement import (
        retire_unqualified_enrichment,
    )
    from polymarket_insider_tracker.ingestor.archive.featuring import catch_up_featuring_gaps

    while not stop_event.is_set():
        try:
            await catch_up_unwarmed_markets(db_manager, archive=archive, coordinator=coordinator)
            await catch_up_featuring_gaps(db_manager, archive=archive)
            await retire_unqualified_enrichment(db_manager, archive=archive)
        except Exception as exc:
            logger.warning("featuring catch-up failed: %s", redact_exception_message(exc))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue


async def catch_up_unwarmed_markets(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator | None = None,
    limit: int = 20,
    fetch_market: GammaFetch | None = None,
    fetch_combo_positions_rows: JsonRowsFetch | None = None,
    fetch_combo_activity_rows: JsonRowsFetch | None = None,
    fetch_token_rows: TokenRowsFetch | None = None,
) -> int:
    """Retry missing-market warms on separate newest-first family queues."""
    if not archive.enabled:
        return 0
    warm = coordinator if coordinator is not None else build_warm_coordinator(archive)
    warmed = 0
    fetchers = (
        fetch_market,
        fetch_combo_positions_rows,
        fetch_combo_activity_rows,
        fetch_token_rows,
    )
    for family, family_limit in _catchup_family_limits(limit):
        rows = await _hot_unwarmed_conditions(db_manager, archive, family, family_limit)
        warmed += await _warm_catchup_rows(
            db_manager,
            archive=archive,
            coordinator=warm,
            rows=rows,
            fetchers=fetchers,
        )
    return warmed


def _catchup_family_limits(limit: int) -> tuple[tuple[str, int], ...]:
    if limit != 20:
        return (("ordinary", limit), ("truncated", limit), ("combo", limit))
    return (
        ("ordinary", DEFAULT_CATCHUP_ORDINARY_LIMIT),
        ("truncated", DEFAULT_CATCHUP_TRUNCATED_LIMIT),
        ("combo", DEFAULT_CATCHUP_COMBO_LIMIT),
    )


async def _warm_catchup_rows(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    coordinator: MarketWarmCoordinator,
    rows: list[tuple[str, str]],
    fetchers: tuple[
        GammaFetch | None,
        JsonRowsFetch | None,
        JsonRowsFetch | None,
        TokenRowsFetch | None,
    ],
) -> int:
    warmed = 0
    fetch_market, fetch_positions, fetch_activity, fetch_tokens = fetchers
    for condition_id, token_id in rows:
        if not coordinator.try_begin(condition_id):
            continue
        kept = False
        try:
            kept = await warm_market_metadata(
                db_manager,
                condition_id=condition_id,
                archive=archive,
                coordinator=coordinator,
                token_id=token_id,
                fetch_market=fetch_market,
                fetch_combo_positions_rows=fetch_positions,
                fetch_combo_activity_rows=fetch_activity,
                fetch_token_rows=fetch_tokens,
            )
        finally:
            coordinator.finish(condition_id, kept=kept)
        warmed += 1 if kept else 0
    return warmed


async def _hot_unwarmed_conditions(
    db_manager: SessionFactory,
    archive: ArchiveSettings,
    family: str,
    limit: int,
) -> list[tuple[str, str]]:
    from polymarket_insider_tracker.ingestor.archive.featuring import hot_cutoff, utc_now

    cutoff = hot_cutoff(now=utc_now(), hot_window_days=archive.hot_window_days)
    missing = ~exists().where(MarketVersionModel.condition_id == TradeModel.condition_id)
    async with db_manager.get_async_session() as session:
        result = await session.execute(
            select(TradeModel.condition_id, TradeModel.token_id)
            .where(TradeModel.trade_ts >= cutoff)
            .where(missing)
            .where(_condition_family_clause(family))
            .order_by(TradeModel.trade_ts.desc())
            .limit(limit * 8)
        )
        return _unique_condition_rows(result.all(), limit)


def _condition_family_clause(family: str) -> Any:
    length = func.length(TradeModel.condition_id)
    combo = TradeModel.condition_id.like(f"{COMBO_CONDITION_PREFIX}%")
    if family == "combo":
        return (length == SHORT_CONDITION_LENGTH) & combo
    if family == "truncated":
        return (length == SHORT_CONDITION_LENGTH) & ~combo
    return length != SHORT_CONDITION_LENGTH


def _unique_condition_rows(rows: Any, limit: int) -> list[tuple[str, str]]:
    unique: list[tuple[str, str]] = []
    seen: set[str] = set()
    for condition_id, token_id in rows:
        key = str(condition_id)
        if key in seen:
            continue
        seen.add(key)
        unique.append((key, str(token_id)))
        if len(unique) >= limit:
            break
    return unique


_HydrateFetcher = Callable[[str, Mapping[str, str]], Awaitable[object]]


async def enrichment_loop(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    stop_event: asyncio.Event,
    interval_seconds: float = 2.0,
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None = None,
    polygon_rpc_url: str | None = None,
    polygon_fallback_rpc_url: str | None = None,
    closers: list[object] | None = None,
) -> None:
    from polymarket_insider_tracker.ingestor.archive.enrichment_arms import default_arm_runners
    from polymarket_insider_tracker.ingestor.archive.enrichment_health import enrichment_health

    runners = default_arm_runners()
    health = enrichment_health()
    funding = _loop_funding_runner(
        archive,
        polygon_rpc_url=polygon_rpc_url,
        polygon_fallback_rpc_url=polygon_fallback_rpc_url,
        closers=closers,
    )
    from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
        shared_http_hydrate_fetcher,
    )

    async with shared_http_hydrate_fetcher() as hydrate_json:
        while not stop_event.is_set():
            worked = await _enrichment_loop_pass(
                db_manager,
                archive=archive,
                runners=runners,
                receipt_fetcher=receipt_fetcher,
                fetch_funding=funding,
                health=health,
                fetch_hydrate_json=hydrate_json,
            )
            await _wait_enrichment_interval(stop_event, interval_seconds, worked=worked)


def _loop_funding_runner(
    archive: ArchiveSettings,
    *,
    polygon_rpc_url: str | None,
    polygon_fallback_rpc_url: str | None,
    closers: list[object] | None,
) -> Callable[..., Awaitable[Any]] | None:
    from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
        build_transfer_funding_runner,
    )

    if not polygon_rpc_url:
        return None
    lookback = archive.funding_max_lookback_blocks or None
    funding = build_transfer_funding_runner(
        polygon_rpc_url,
        fallback_rpc_url=polygon_fallback_rpc_url,
        max_lookback_blocks=lookback,
        logs_rpc_url=archive.dedicated_funding_logs_url,
    )
    if closers is not None:
        closers.append(funding)
    return funding


async def _enrichment_loop_pass(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    runners: dict[str, Any],
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None,
    fetch_funding: Callable[..., Awaitable[Any]] | None,
    health: Any,
    fetch_hydrate_json: _HydrateFetcher | None = None,
) -> bool:
    try:
        return await enrichment_pass(
            db_manager,
            archive=archive,
            runners=runners,
            receipt_fetcher=receipt_fetcher,
            fetch_funding=fetch_funding,
            fetch_hydrate_json=fetch_hydrate_json,
        )
    except Exception as exc:
        health.record_loop_error()
        logger.warning("enrichment loop error: %s", redact_exception_message(exc))
        return False


async def _wait_enrichment_interval(
    stop_event: asyncio.Event, interval_seconds: float, *, worked: bool
) -> None:
    if worked:
        await asyncio.sleep(0)
        return
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
    except TimeoutError:
        return


async def enrichment_pass(
    db_manager: SessionFactory,
    *,
    archive: ArchiveSettings,
    runners: dict[str, Any],
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None = None,
    fetch_funding: Callable[..., Awaitable[Any]] | None = None,
    fetch_hydrate_json: _HydrateFetcher | None = None,
) -> bool:
    claimed = await _claim_committed_work(db_manager, archive=archive)
    if claimed is None:
        return False
    try:
        return await _finish_claimed_work(
            db_manager,
            claimed,
            archive=archive,
            runners=runners,
            receipt_fetcher=receipt_fetcher,
            fetch_funding=fetch_funding,
            fetch_hydrate_json=fetch_hydrate_json,
        )
    except Exception as exc:
        if is_deadlock(exc):
            return await _retry_claimed_work(
                db_manager,
                claimed,
                archive=archive,
                runners=runners,
                receipt_fetcher=receipt_fetcher,
                fetch_funding=fetch_funding,
                first_error=exc,
                fetch_hydrate_json=fetch_hydrate_json,
            )
        await _release_claimed_work(db_manager, claimed.work_id)
        raise


async def _retry_claimed_work(
    db_manager: SessionFactory,
    claimed: _ClaimedWork,
    *,
    archive: ArchiveSettings,
    runners: dict[str, Any],
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None,
    fetch_funding: Callable[..., Awaitable[Any]] | None,
    first_error: Exception,
    fetch_hydrate_json: _HydrateFetcher | None = None,
) -> bool:
    logger.warning("enrichment deadlock; retrying once: %s", redact_exception_message(first_error))
    try:
        return await _finish_claimed_work(
            db_manager,
            claimed,
            archive=archive,
            runners=runners,
            receipt_fetcher=receipt_fetcher,
            fetch_funding=fetch_funding,
            fetch_hydrate_json=fetch_hydrate_json,
        )
    except Exception:
        await _release_claimed_work(db_manager, claimed.work_id)
        raise


class _ClaimedWork:
    """Committed enrichment claim identity used across later sessions."""

    def __init__(self, work_id: int, observation_id: str, trade_ts: datetime, trigger: str) -> None:
        self.work_id = work_id
        self.observation_id = observation_id
        self.trade_ts = trade_ts
        self.trigger = trigger


async def _claim_committed_work(
    db_manager: SessionFactory, *, archive: ArchiveSettings
) -> _ClaimedWork | None:
    from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

    now = datetime.now(UTC)
    stale_before = now - timedelta(seconds=max(300, int(archive.enrichment_wall_seconds) * 2))
    async with db_manager.get_async_session() as session:
        repo = FeaturingEnrichmentRepository(session)
        await repo.requeue_stale_running(cutoff=stale_before)
        work = await repo.claim_next_pending(
            now=now,
            concurrency=max(1, int(archive.enrichment_concurrency)),
        )
        if work is None:
            await session.commit()
            return None
        claimed = _ClaimedWork(work.work_id, work.observation_id, work.trade_ts, work.trigger)
        await session.commit()
        return claimed


async def _finish_claimed_work(
    db_manager: SessionFactory,
    claimed: _ClaimedWork,
    *,
    archive: ArchiveSettings,
    runners: dict[str, Any],
    receipt_fetcher: Callable[[str], Awaitable[Any]] | None,
    fetch_funding: Callable[..., Awaitable[Any]] | None,
    fetch_hydrate_json: _HydrateFetcher | None = None,
) -> bool:
    from polymarket_insider_tracker.ingestor.archive.enrichment import ArmRunner, enrich_work_item
    from polymarket_insider_tracker.ingestor.archive.enrichment_health import enrichment_health
    from polymarket_insider_tracker.ingestor.archive.wallet_hydrate_fetch import (
        build_http_hydrate_fetcher,
    )
    from polymarket_insider_tracker.storage.models import EnrichmentWorkItemModel
    from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

    typed_runners = cast(dict[str, ArmRunner], runners)
    hydrate_json = fetch_hydrate_json or build_http_hydrate_fetcher()
    async with db_manager.get_async_session() as session:
        repo = FeaturingEnrichmentRepository(session)
        work = await session.get(EnrichmentWorkItemModel, claimed.work_id)
        if work is None:
            return False
        result = await enrich_work_item(
            session,
            work,
            archive=archive,
            runners=typed_runners,
            fetch_receipt=receipt_fetcher,
            fetch_hydrate_json=hydrate_json,
            fetch_funding=fetch_funding,
        )
        enrichment_health().record_attempt(result.statuses)
        finished = datetime.now(UTC)
        if result.trade_missing:
            await repo.abandon_work(
                work.work_id,
                finished_at=finished,
                last_error="trade_missing",
            )
        else:
            await repo.complete_work(work.work_id, finished_at=finished)
        await session.commit()
        return True


async def _release_claimed_work(db_manager: SessionFactory, work_id: int) -> None:
    from polymarket_insider_tracker.storage.repos import FeaturingEnrichmentRepository

    async with db_manager.get_async_session() as session:
        await FeaturingEnrichmentRepository(session).release_running_work(work_id)
        await session.commit()


def is_deadlock(exc: BaseException) -> bool:
    current: BaseException | None = exc
    while current is not None:
        if _deadlock_marker(current):
            return True
        current = current.__cause__ or current.__context__
    return False


def _deadlock_marker(exc: BaseException) -> bool:
    sqlstate = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    if sqlstate == "40P01":
        return True
    return "deadlock detected" in str(exc).lower()


async def stop_archive_workers(handles: ArchiveWorkerHandles) -> None:
    if handles.stop_event is not None:
        handles.stop_event.set()
    from polymarket_insider_tracker.ingestor.archive.featuring import (
        drain_featuring_background_tasks,
    )

    await drain_featuring_background_tasks()
    await _cancel_task(handles.repair_task)
    await _cancel_task(handles.catchup_task)
    await _cancel_task(handles.partition_task)
    tasks = handles.enrichment_tasks or (
        [handles.enrichment_task] if handles.enrichment_task is not None else []
    )
    for task in tasks:
        await _cancel_task(task)
    await _close_archive_rpc(handles.closers)
    handles.closers.clear()


async def _close_archive_rpc(closers: list[object]) -> None:
    for closer in closers:
        await _close_one_rpc(closer)


async def _close_one_rpc(closer: object) -> None:
    close = getattr(closer, "aclose", None)
    if not callable(close):
        return
    try:
        result = close()
        if inspect.isawaitable(result):
            await result
    except Exception as exc:
        logger.warning("archive rpc close failed: %s", redact_exception_message(exc))


async def _cancel_task(task: asyncio.Task[None] | None) -> None:
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return
