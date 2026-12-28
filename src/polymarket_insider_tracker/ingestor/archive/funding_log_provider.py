"""Shared rate limit, retries, and circuit breaker for funding ``eth_getLogs``."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from eth_typing import HexStr
from web3 import AsyncWeb3

from polymarket_insider_tracker.profiler._funding_rpc import (
    TRANSFER_EVENT_TOPIC,
    TransferLogHost,
    is_pruned_history_error,
)

__all__ = [
    "CIRCUIT_OPEN",
    "LogChunk",
    "LogProviderGuard",
    "address_topic",
    "fetch_collateral_chunk",
    "fetch_event_chunk",
    "fetch_receipt_logs",
    "shared_log_provider_guard",
]

CIRCUIT_OPEN = "circuit_open"
_REQUESTS_PER_SECOND = 8.0
_FAILURE_THRESHOLD = 5
_OPEN_SECONDS = 60.0
_RETRY_DELAYS = (0.25, 1.0)
_UNINDEXED_TIP_BLOCKS = 8


class LogProviderGuard:
    """Paces requests to one log provider and pauses them while it keeps failing."""

    def __init__(
        self,
        *,
        requests_per_second: float = _REQUESTS_PER_SECOND,
        failure_threshold: int = _FAILURE_THRESHOLD,
        open_seconds: float = _OPEN_SECONDS,
        retry_delays: tuple[float, ...] = _RETRY_DELAYS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._interval = 1.0 / requests_per_second
        self._failure_threshold = failure_threshold
        self._open_seconds = open_seconds
        self.retry_delays = retry_delays
        self._clock = clock
        self.sleep = sleep
        self._next_slot = 0.0
        self._failures = 0
        self._open_until = 0.0

    def is_open(self) -> bool:
        return self._clock() < self._open_until

    async def acquire(self) -> None:
        now = self._clock()
        slot = max(now, self._next_slot)
        self._next_slot = slot + self._interval
        if slot > now:
            await self.sleep(slot - now)

    def record_success(self) -> None:
        self._failures = 0
        self._open_until = 0.0

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._open_until = self._clock() + self._open_seconds


_GUARDS: dict[str, LogProviderGuard] = {}


def shared_log_provider_guard(provider: str) -> LogProviderGuard:
    """One guard per provider host across every enrichment worker in this process."""
    guard = _GUARDS.get(provider)
    if guard is None:
        guard = LogProviderGuard()
        _GUARDS[provider] = guard
    return guard


@dataclass(frozen=True)
class LogChunk:
    logs: list[dict[str, object]]
    covered_to: int
    pruned: bool = False
    failure: str | None = None


@dataclass(frozen=True)
class _Query:
    host: TransferLogHost
    guard: LogProviderGuard
    charge: Callable[[], bool]
    addresses: Sequence[str]
    topics: list[HexStr | None]


def address_topic(address: str) -> HexStr:
    return HexStr("0x" + address.lower().removeprefix("0x").zfill(64))


async def fetch_collateral_chunk(
    host: TransferLogHost,
    guard: LogProviderGuard,
    *,
    wallet: str,
    tokens: Sequence[str],
    from_block: int,
    to_block: int,
    charge: Callable[[], bool],
    at_head: bool = False,
) -> LogChunk:
    """Read inbound Transfer logs for every token in one request, with retries.

    ``charge`` spends one budget unit per request and returns False when spent.
    """
    return await fetch_event_chunk(
        host,
        guard,
        addresses=tokens,
        topics=[TRANSFER_EVENT_TOPIC, None, address_topic(wallet)],
        from_block=from_block,
        to_block=to_block,
        charge=charge,
        at_head=at_head,
    )


async def fetch_event_chunk(
    host: TransferLogHost,
    guard: LogProviderGuard,
    *,
    addresses: Sequence[str],
    topics: list[HexStr | None],
    from_block: int,
    to_block: int,
    charge: Callable[[], bool],
    at_head: bool = False,
) -> LogChunk:
    """Read one event filter over a block range, with retries."""
    query = _Query(host, guard, charge, addresses, topics)
    chunk = await _attempt(query, from_block, to_block)
    last = len(guard.retry_delays) - 1
    for attempt, delay in enumerate(guard.retry_delays):
        if not _retryable(chunk):
            break
        await guard.sleep(delay)
        to_block = _retry_end(chunk, from_block, to_block, at_head=at_head and attempt == last)
        chunk = await _attempt(query, from_block, to_block)
    _settle(guard, chunk)
    return chunk


async def fetch_receipt_logs(
    host: TransferLogHost,
    guard: LogProviderGuard,
    *,
    tx_hash: str,
    charge: Callable[[], bool],
) -> LogChunk:
    """Read every log of one transaction, with retries."""
    chunk = await _receipt_attempt(host, guard, tx_hash, charge)
    for delay in guard.retry_delays:
        if not _retryable(chunk):
            break
        await guard.sleep(delay)
        chunk = await _receipt_attempt(host, guard, tx_hash, charge)
    _settle(guard, chunk)
    return chunk


async def _receipt_attempt(
    host: TransferLogHost, guard: LogProviderGuard, tx_hash: str, charge: Callable[[], bool]
) -> LogChunk:
    refused = _refusal(guard, charge)
    if refused is not None:
        return LogChunk([], 0, failure=refused)
    await guard.acquire()
    try:
        receipt = await host.select_web3().eth.get_transaction_receipt(HexStr(tx_hash))
    except Exception as exc:
        return _failed_chunk(exc, 0)
    return _receipt_chunk(receipt.get("logs"))


def _receipt_chunk(logs: object) -> LogChunk:
    if not isinstance(logs, list):
        return LogChunk([], 0, failure="receipt_unreadable")
    entries = cast(list[object], logs)
    return LogChunk([dict(cast(Mapping[str, object], log)) for log in entries], 0)


def _refusal(guard: LogProviderGuard, charge: Callable[[], bool]) -> str | None:
    if guard.is_open():
        return CIRCUIT_OPEN
    if not charge():
        return "rpc_budget"
    return None


def _retryable(chunk: LogChunk) -> bool:
    return chunk.failure is not None and chunk.failure not in (CIRCUIT_OPEN, "rpc_budget")


def _retry_end(chunk: LogChunk, from_block: int, to_block: int, *, at_head: bool) -> int:
    if at_head and chunk.failure == "invalid_block_range":
        return max(from_block, to_block - _UNINDEXED_TIP_BLOCKS)
    return to_block


def _settle(guard: LogProviderGuard, chunk: LogChunk) -> None:
    if chunk.failure is None:
        guard.record_success()
    elif _retryable(chunk):
        guard.record_failure()


async def _attempt(query: _Query, from_block: int, to_block: int) -> LogChunk:
    refused = _refusal(query.guard, query.charge)
    if refused is not None:
        return LogChunk([], to_block, failure=refused)
    await query.guard.acquire()
    try:
        logs = await _get_logs(query, from_block, to_block)
    except Exception as exc:
        return _failed_chunk(exc, to_block)
    return LogChunk([dict(log) for log in logs], to_block)


def _failed_chunk(exc: Exception, to_block: int) -> LogChunk:
    if is_pruned_history_error(exc):
        return LogChunk([], to_block, pruned=True)
    return LogChunk([], to_block, failure=_failure_cause(exc))


async def _get_logs(
    query: _Query, from_block: int, to_block: int
) -> Sequence[Mapping[str, object]]:
    return await query.host.select_web3().eth.get_logs(
        {
            "address": [AsyncWeb3.to_checksum_address(item) for item in query.addresses],
            "topics": query.topics,
            "fromBlock": from_block,
            "toBlock": to_block,
        }
    )


def _failure_cause(exc: Exception) -> str:
    """A short cause with no provider text, which can carry credentials."""
    text = str(exc).lower()
    if "invalid block range" in text:
        return "invalid_block_range"
    if "429" in text or "rate limit" in text or "too many requests" in text:
        return "rate_limited"
    return type(exc).__name__
