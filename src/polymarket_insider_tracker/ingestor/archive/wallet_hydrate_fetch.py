"""Budgeted Data API lifetime hydrate walk (injectable transport)."""

from __future__ import annotations

import asyncio
import base64
import json
import math
import time
import zlib
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import Any

import httpx

from polymarket_insider_tracker.endpoints import OFFICIAL_V2_TRADES_URL
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.ingestor.v2_page import (
    V2_PAGE_LIMIT,
    V2AcquisitionError,
    V2Page,
    V2PageRequest,
    parse_v2_page,
)

__all__ = [
    "DATA_API_V2_BASE",
    "HYDRATE_PAGE_LIMIT",
    "HydrateWalkResult",
    "HydrateJsonFetcher",
    "HydrateResumeState",
    "build_http_hydrate_fetcher",
    "decode_resume_state",
    "encode_resume_state",
    "estimated_walk_pages",
    "page_budget_for_stats",
    "shared_http_hydrate_fetcher",
    "stats_trades_hint",
    "walk_lifetime_hydrate",
]

DATA_API_V2_BASE = OFFICIAL_V2_TRADES_URL.rsplit("/trades", 1)[0]
_PAGE_LIMIT = 100
HYDRATE_PAGE_LIMIT = _PAGE_LIMIT

HydrateJsonFetcher = Callable[[str, Mapping[str, str]], Awaitable[object]]


@dataclass(frozen=True)
class HydrateResumeState:
    """Where a truncated walk stopped, so an upgrade can continue it."""

    end_epoch: int
    pages_used: int
    trades: dict[str, Any]
    trades_cursor: str | None
    trades_done: bool
    closed: dict[str, Any]
    closed_cursor: str | None


@dataclass(frozen=True)
class HydrateWalkResult:
    status: str
    lifetime_is_first_trade: bool | None
    payload: dict[str, Any]
    event_horizon_at: datetime | None
    pages_used: int
    resume: HydrateResumeState | None = None


_PAGE_RETRY_DELAYS = (0.25, 1.0)
_WALK_ERRORS = (httpx.HTTPError, V2AcquisitionError, ValueError, TypeError, KeyError)


def _never_expired() -> bool:
    return False


@dataclass
class _WalkLimits:
    page_budget: int
    fetch_json: HydrateJsonFetcher
    expired: Callable[[], bool] = _never_expired
    pages: int = 0

    def open(self) -> bool:
        return self.pages < self.page_budget and not self.expired()

    async def fetch(self, path: str, params: Mapping[str, str]) -> object:
        body = await _fetch_page_with_retry(self.fetch_json, path, params, expired=self.expired)
        self.pages += 1
        return body


async def _fetch_page_with_retry(
    fetch_json: HydrateJsonFetcher,
    path: str,
    params: Mapping[str, str],
    *,
    expired: Callable[[], bool],
) -> object:
    for delay in _PAGE_RETRY_DELAYS:
        try:
            return await fetch_json(path, params)
        except httpx.HTTPError as exc:
            await _back_off(exc, delay, expired)
    return await fetch_json(path, params)


async def _back_off(exc: httpx.HTTPError, delay: float, expired: Callable[[], bool]) -> None:
    if not _retryable(exc) or expired():
        raise exc
    await asyncio.sleep(delay)


def _retryable(exc: httpx.HTTPError) -> bool:
    if not isinstance(exc, httpx.HTTPStatusError):
        return True
    code = exc.response.status_code
    return code == 429 or code >= 500


async def walk_lifetime_hydrate(
    *,
    proxy_wallet: str,
    trade_ts: datetime,
    page_budget: int,
    fetch_json: HydrateJsonFetcher,
    page_budget_heavy: int | None = None,
    expired: Callable[[], bool] | None = None,
    resume: HydrateResumeState | None = None,
    resume_stats: dict[str, Any] | None = None,
) -> HydrateWalkResult:
    """Walk user-stats + user trades with ``end`` at trade_ts under a page budget.

    ``expired`` stops the walk between pages. ``resume`` continues a truncated
    walk of the same fill; ``page_budget`` is then the number of new pages.
    """
    if max(page_budget, page_budget_heavy or 0) < 1:
        return _result("skipped_budget", None, {"source": "data_api_v2", "truncated": True}, 0)
    limits = _WalkLimits(max(0, page_budget), fetch_json, expired or _never_expired)
    walk = _walk_body(
        proxy_wallet=proxy_wallet,
        trade_ts=trade_ts,
        limits=limits,
        page_budget_heavy=page_budget_heavy,
        resume=resume,
        resume_stats=resume_stats,
    )
    return await _failed_on_error(walk, trade_ts)


async def _failed_on_error(
    walk: Awaitable[HydrateWalkResult], trade_ts: datetime
) -> HydrateWalkResult:
    try:
        return await walk
    except _WALK_ERRORS as exc:
        return _failed_walk(exc, trade_ts)


def stats_trades_hint(stats: Mapping[str, Any] | None) -> int | None:
    """Lifetime fill count from Data API user-stats ``all_time_pnl.trade_count``."""
    if stats is None:
        return None
    all_time = json_object(stats.get("all_time_pnl"))
    if all_time is None:
        return None
    raw = all_time.get("trade_count")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    return int(raw)


def estimated_walk_pages(payload: Mapping[str, Any]) -> int:
    """Pages a full walk needs: stats, trade pages, and closed-position pages."""
    walked = _count(payload.get("trade_count"))
    hint = stats_trades_hint(json_object(payload.get("user_stats"))) or 0
    fills = max(hint, walked)
    markets = _count(payload.get("market_count"))
    projected = math.ceil(markets * fills / walked) if walked > 0 else markets
    closed = max(_count(payload.get("resolved_bets")), projected)
    return 1 + max(1, math.ceil(fills / V2_PAGE_LIMIT)) + max(1, math.ceil(closed / _PAGE_LIMIT))


def _count(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, int(value))


def page_budget_for_stats(
    *, page_budget: int, page_budget_heavy: int | None, stats: Mapping[str, Any]
) -> int:
    """Escalate to heavy pages when the fill count needs more than the standard cap."""
    if page_budget_heavy is None or page_budget_heavy <= page_budget:
        return page_budget
    hint = stats_trades_hint(stats)
    if hint is None:
        return page_budget
    # One page is spent on user-stats and one on closed positions.
    standard_trade_capacity = max(0, page_budget - 2) * V2_PAGE_LIMIT
    heavy_trade_capacity = max(0, page_budget_heavy - 2) * V2_PAGE_LIMIT
    if standard_trade_capacity < hint <= heavy_trade_capacity:
        return page_budget_heavy
    return page_budget


def encode_resume_state(state: HydrateResumeState) -> str:
    raw = json.dumps(asdict(state), separators=(",", ":")).encode()
    return base64.b64encode(zlib.compress(raw)).decode("ascii")


def decode_resume_state(value: object) -> HydrateResumeState | None:
    if not isinstance(value, str):
        return None
    try:
        body: dict[str, Any] | None = json_object(
            json.loads(zlib.decompress(base64.b64decode(value)))
        )
        return HydrateResumeState(**body) if body is not None else None
    except (ValueError, TypeError, zlib.error):
        return None


def _first_trade_clock(
    walk: _TradeWalkStats, trade_ts: datetime, *, status: str, empty: bool
) -> int | None:
    """Prior trades keep their earliest timestamp; a complete empty walk uses this trade."""
    if status == "hit" and empty:
        return int(trade_ts.timestamp())
    return walk.first_trade_ts


def _failed_walk(exc: Exception, trade_ts: datetime) -> HydrateWalkResult:
    return _result(
        "failed",
        None,
        {"source": "data_api_v2", "error": type(exc).__name__},
        0,
        horizon=trade_ts,
    )


async def _walk_body(
    *,
    proxy_wallet: str,
    trade_ts: datetime,
    limits: _WalkLimits,
    page_budget_heavy: int | None,
    resume: HydrateResumeState | None,
    resume_stats: dict[str, Any] | None,
) -> HydrateWalkResult:
    if resume is not None and resume_stats is not None:
        return await _resume_walk(proxy_wallet, trade_ts, limits, resume, resume_stats)
    stats_body = await limits.fetch(f"{DATA_API_V2_BASE}/user-stats", {"user": proxy_wallet})
    stats = _user_stats_payload(stats_body)
    if stats is None:
        return _result(
            "miss",
            None,
            {"source": "data_api_v2", "user_stats": None, "trade_count": 0},
            limits.pages,
            horizon=trade_ts,
        )
    limits.page_budget = page_budget_for_stats(
        page_budget=limits.page_budget, page_budget_heavy=page_budget_heavy, stats=stats
    )
    if limits.page_budget < 1:
        return _result("skipped_budget", None, {"source": "data_api_v2", "truncated": True}, 0)
    return await _walk_pages(proxy_wallet, trade_ts, limits, stats, _WalkProgress())


async def _resume_walk(
    proxy_wallet: str,
    trade_ts: datetime,
    limits: _WalkLimits,
    resume: HydrateResumeState,
    stats: dict[str, Any],
) -> HydrateWalkResult:
    progress = _WalkProgress.from_resume(resume)
    result = await _walk_pages(proxy_wallet, trade_ts, limits, stats, progress)
    if result.resume is None:
        return result
    total = resume.pages_used + result.resume.pages_used
    return replace(result, resume=replace(result.resume, pages_used=total))


async def _walk_pages(
    proxy_wallet: str,
    trade_ts: datetime,
    limits: _WalkLimits,
    stats: dict[str, Any],
    progress: _WalkProgress,
) -> HydrateWalkResult:
    end_epoch = int(trade_ts.timestamp())
    await _walk_trades(proxy_wallet, end_epoch, limits, progress)
    walk = progress.trades.to_stats(truncated=not progress.trades_done, pages=limits.pages)
    closed = await _walk_closed_positions(proxy_wallet, end_epoch, limits, progress)
    result = _completed_walk(stats, walk, closed, trade_ts)
    if result.status != "partial":
        return result
    return replace(result, resume=progress.to_resume(end_epoch, limits.pages))


@dataclass(frozen=True)
class _TradeWalkStats:
    trade_count: int
    market_count: int
    first_trade_ts: int | None
    last_trade_ts: int | None
    volume_usdc: float | None
    truncated: bool
    pages: int


@dataclass(frozen=True)
class _ClosedWalkStats:
    resolved_bets: int
    wins: int
    expected_wins: float | None
    realized_pnl_sum: float | None
    cost_basis_sum: float | None
    truncated: bool
    pages: int


def _completed_walk(
    stats: dict[str, Any],
    walk: _TradeWalkStats,
    closed: _ClosedWalkStats,
    trade_ts: datetime,
) -> HydrateWalkResult:
    truncated = walk.truncated or closed.truncated
    status = "partial" if truncated else "hit"
    empty = walk.trade_count == 0 and not truncated
    first = empty if status == "hit" else None
    first_ts = _first_trade_clock(walk, trade_ts, status=status, empty=empty)
    return _result(
        status,
        first,
        {
            "source": "data_api_v2",
            "user_stats": stats,
            "trade_count": walk.trade_count,
            "market_count": walk.market_count,
            "first_trade_ts": first_ts,
            "last_trade_ts": walk.last_trade_ts,
            "lifetime_volume_usdc": walk.volume_usdc,
            "resolved_bets": closed.resolved_bets,
            "wins": closed.wins,
            "expected_wins": closed.expected_wins,
            "realized_pnl_sum": closed.realized_pnl_sum,
            "cost_basis_sum": closed.cost_basis_sum,
            "closed_sort": "timestamp_asc",
            "truncated": truncated,
        },
        closed.pages,
        horizon=trade_ts,
    )


async def _walk_trades(
    proxy_wallet: str, end_epoch: int, limits: _WalkLimits, progress: _WalkProgress
) -> None:
    prior_end = max(1, end_epoch - 1)
    while not progress.trades_done and limits.open():
        request = V2PageRequest(
            taker_only=False,
            start=1,
            end=prior_end,
            cursor=progress.trades_cursor,
        )
        params = {"user": proxy_wallet, **request.params()}
        body = await limits.fetch(f"{DATA_API_V2_BASE}/trades", params)
        page = parse_v2_page(request, body, received_at=time.time())
        progress.trades.add_rows(page.rows)
        progress.trades_done = not page.pagination.has_more
        progress.trades_cursor = page.pagination.next_cursor


async def _walk_closed_positions(
    proxy_wallet: str, end_epoch: int, limits: _WalkLimits, progress: _WalkProgress
) -> _ClosedWalkStats:
    if not progress.closed_started and not limits.open():
        return _ClosedWalkStats(0, 0, None, None, None, True, limits.pages)
    while limits.open():
        page = await _fetch_closed_page(
            proxy_wallet=proxy_wallet,
            end_epoch=end_epoch,
            cursor=progress.closed_cursor,
            limits=limits,
        )
        progress.closed_started = True
        progress.closed.add_rows(page.rows, end_epoch=end_epoch)
        if not page.pagination.has_more:
            return progress.closed.to_stats(truncated=False, pages=limits.pages)
        progress.closed_cursor = page.pagination.next_cursor
    return progress.closed.to_stats(truncated=True, pages=limits.pages)


async def _fetch_closed_page(
    *,
    proxy_wallet: str,
    end_epoch: int,
    cursor: str | None,
    limits: _WalkLimits,
) -> V2Page:
    params = _closed_params(proxy_wallet, end_epoch=end_epoch, cursor=cursor)
    body = await limits.fetch(f"{DATA_API_V2_BASE}/positions", params)
    request = V2PageRequest(taker_only=False, start=1, end=end_epoch, cursor=cursor)
    return parse_v2_page(request, body, received_at=time.time())


@dataclass
class _ClosedTally:
    resolved: int = 0
    wins: int = 0
    expected: float = 0.0
    prices_complete: bool = True
    pnl_sum: float = 0.0
    pnl_complete: bool = True
    cost_sum: float = 0.0
    cost_complete: bool = True

    def add_rows(self, rows: tuple[object, ...], *, end_epoch: int) -> None:
        for row in rows:
            self._add_row(row, end_epoch=end_epoch)

    def _add_row(self, row: object, *, end_epoch: int) -> None:
        outcome = _closed_row_outcome(row, end_epoch=end_epoch)
        if outcome is None:
            return
        self.resolved += 1
        self.wins += int(outcome.won)
        self._add_price(outcome.avg_price)
        self._add_pnl(outcome.realized_pnl)
        self._add_cost(outcome.cost_basis)

    def _add_price(self, avg_price: float | None) -> None:
        if avg_price is None:
            self.prices_complete = False
            return
        self.expected += avg_price

    def _add_pnl(self, pnl: float | None) -> None:
        if pnl is None:
            self.pnl_complete = False
            return
        self.pnl_sum += pnl

    def _add_cost(self, cost: float | None) -> None:
        if cost is None or cost <= 0:
            self.cost_complete = False
            return
        self.cost_sum += cost

    def to_stats(self, *, truncated: bool, pages: int) -> _ClosedWalkStats:
        expected = self.expected if self.prices_complete else None
        pnl = self.pnl_sum if self.pnl_complete else None
        cost = self.cost_sum if self.cost_complete else None
        return _ClosedWalkStats(self.resolved, self.wins, expected, pnl, cost, truncated, pages)


@dataclass
class _TradeWalkAccumulator:
    trade_count: int = 0
    markets: set[str] | None = None
    first_ts: int | None = None
    last_ts: int | None = None
    volume: float = 0.0
    volume_complete: bool = True

    def __post_init__(self) -> None:
        if self.markets is None:
            self.markets = set()

    def add_rows(self, rows: tuple[object, ...]) -> None:
        for row in rows:
            self._add_row(row)

    def _add_row(self, row: object) -> None:
        self.trade_count += 1
        mapping = json_object(row)
        if mapping is None:
            self.volume_complete = False
            return
        market = _row_market_id(mapping)
        if market is not None:
            assert self.markets is not None
            self.markets.add(market)
        ts = _row_timestamp(mapping)
        self.first_ts = _earlier_ts(self.first_ts, ts)
        self.last_ts = _later_ts(self.last_ts, ts)
        self._add_notional(_row_trade_notional(mapping))

    def _add_notional(self, notional: float | None) -> None:
        if notional is None or notional <= 0:
            self.volume_complete = False
            return
        self.volume += notional

    def to_stats(self, *, truncated: bool, pages: int) -> _TradeWalkStats:
        assert self.markets is not None
        volume = self.volume if self.volume_complete else None
        return _TradeWalkStats(
            self.trade_count,
            len(self.markets),
            self.first_ts,
            self.last_ts,
            volume,
            truncated,
            pages,
        )


@dataclass
class _WalkProgress:
    trades: _TradeWalkAccumulator = field(default_factory=_TradeWalkAccumulator)
    trades_cursor: str | None = None
    trades_done: bool = False
    closed: _ClosedTally = field(default_factory=_ClosedTally)
    closed_cursor: str | None = None
    closed_started: bool = False

    def to_resume(self, end_epoch: int, pages: int) -> HydrateResumeState:
        trades = asdict(self.trades)
        markets = self.trades.markets or set()
        # Market ids are only needed while the trade walk is unfinished.
        trades["markets"] = [] if self.trades_done else sorted(markets)
        trades["market_count"] = len(markets)
        return HydrateResumeState(
            end_epoch=end_epoch,
            pages_used=pages,
            trades=trades,
            trades_cursor=self.trades_cursor,
            trades_done=self.trades_done,
            closed=asdict(self.closed),
            closed_cursor=self.closed_cursor,
        )

    @classmethod
    def from_resume(cls, state: HydrateResumeState) -> _WalkProgress:
        trades = dict(state.trades)
        market_count = int(trades.pop("market_count"))
        stored = {str(market) for market in trades.pop("markets")}
        if state.trades_done:
            stored = {f"#{index}" for index in range(market_count)}
        return cls(
            trades=_TradeWalkAccumulator(markets=stored, **trades),
            trades_cursor=state.trades_cursor,
            trades_done=state.trades_done,
            closed=_ClosedTally(**state.closed),
            closed_cursor=state.closed_cursor,
            closed_started=state.closed_cursor is not None,
        )


def _closed_params(proxy_wallet: str, *, end_epoch: int, cursor: str | None) -> dict[str, str]:
    # TIMESTAMP spine avoids REALIZED_PNL-first pages biasing wins under page caps.
    params = {
        "user": proxy_wallet,
        "status": "CLOSED",
        "end": str(end_epoch),
        "sort_by": "TIMESTAMP",
        "sort_direction": "ASC",
    }
    if cursor is None:
        params["limit"] = str(_PAGE_LIMIT)
    else:
        params["cursor"] = cursor
    return params


@dataclass(frozen=True)
class _ClosedRowOutcome:
    won: bool
    avg_price: float | None
    realized_pnl: float | None
    cost_basis: float | None


def _closed_row_outcome(row: object, *, end_epoch: int) -> _ClosedRowOutcome | None:
    mapping = json_object(row)
    if mapping is None:
        return None
    closed_at = _row_timestamp_key(mapping, "last_event_at")
    if closed_at is None or closed_at >= end_epoch:
        return None
    avg = _row_float_keys(mapping, ("avg_price", "avgPrice"))
    pnl = _row_float_keys(mapping, ("realized_pnl", "realizedPnl"))
    won = pnl is not None and pnl > 0
    return _ClosedRowOutcome(
        won=won,
        avg_price=avg,
        realized_pnl=pnl,
        cost_basis=_closed_cost_basis(mapping, avg_price=avg),
    )


def _closed_cost_basis(row: Mapping[str, object], *, avg_price: float | None) -> float | None:
    direct = _row_float_keys(row, ("initial_value", "initialValue", "total_bought", "totalBought"))
    if direct is not None and direct > 0:
        return direct
    size = _row_float_keys(row, ("size", "total_size", "totalSize"))
    if size is None or avg_price is None or size <= 0 or avg_price <= 0:
        return None
    return size * avg_price


def _earlier_ts(current: int | None, candidate: int | None) -> int | None:
    if candidate is None:
        return current
    if current is None:
        return candidate
    return min(current, candidate)


def _later_ts(current: int | None, candidate: int | None) -> int | None:
    if candidate is None:
        return current
    if current is None:
        return candidate
    return max(current, candidate)


def _row_trade_notional(row: Mapping[str, object]) -> float | None:
    direct = _row_float_keys(row, ("notional_usdc", "notionalUsdc", "usdcSize", "usdc_size"))
    if direct is not None and direct > 0:
        return direct
    size = _row_float_keys(row, ("size",))
    price = _row_float_keys(row, ("price",))
    if size is None or price is None or size <= 0 or price <= 0:
        return None
    return size * price


def _row_market_id(row: Mapping[str, object]) -> str | None:
    for key in ("conditionId", "condition_id", "market"):
        value = row.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _row_timestamp(row: Mapping[str, object]) -> int | None:
    return _row_timestamp_key(row, "timestamp")


def _row_timestamp_key(row: Mapping[str, object], key: str) -> int | None:
    value = row.get(key)
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _row_float_keys(row: Mapping[str, object], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        parsed = _parse_float(row.get(key))
        if parsed is not None:
            return parsed
    return None


def _parse_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def build_http_hydrate_fetcher(
    client: httpx.AsyncClient | None = None,
) -> HydrateJsonFetcher:
    async def _fetch(path: str, params: Mapping[str, str]) -> object:
        if client is not None:
            response = await client.get(path, params=dict(params))
            response.raise_for_status()
            return response.json()
        async with httpx.AsyncClient(timeout=15.0) as owned:
            response = await owned.get(path, params=dict(params))
            response.raise_for_status()
            return response.json()

    return _fetch


@asynccontextmanager
async def shared_http_hydrate_fetcher() -> AsyncGenerator[HydrateJsonFetcher]:
    """One HTTP client reused for every hydrate page of a worker."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        yield build_http_hydrate_fetcher(client)


def _user_stats_payload(body: object) -> dict[str, Any] | None:
    mapping = json_object(body)
    if mapping is None:
        raise ValueError("user-stats body is not a mapping")
    data = mapping.get("data")
    if data is None:
        return None
    payload = json_object(data)
    if payload is None:
        raise ValueError("user-stats data is not a mapping")
    return payload


def _result(
    status: str,
    first: bool | None,
    payload: dict[str, Any],
    pages: int,
    *,
    horizon: datetime | None = None,
) -> HydrateWalkResult:
    return HydrateWalkResult(
        status=status,
        lifetime_is_first_trade=first,
        payload=payload,
        event_horizon_at=horizon,
        pages_used=pages,
    )
