"""Transfer-log funding lookup helpers for the archive funding arm."""

from __future__ import annotations

import inspect
import logging
from abc import abstractmethod
from collections.abc import Awaitable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Protocol

from sqlalchemy import select

from polymarket_insider_tracker.ingestor.archive.dune_exact_funding import (
    preserve_curated_first_fund,
)
from polymarket_insider_tracker.ingestor.archive.enrichment import ArmContext, BudgetLedger
from polymarket_insider_tracker.ingestor.archive.funding_inflow import (
    COLLATERAL_TOKENS,
    POLYMARKET_PROTOCOL_CONTRACTS,
    PUSD,
    InboundTransfer,
    InflowClassifier,
    is_external_inbound,
)
from polymarket_insider_tracker.ingestor.archive.funding_log_provider import (
    CIRCUIT_OPEN,
    LogChunk,
    LogProviderGuard,
    fetch_collateral_chunk,
    shared_log_provider_guard,
)
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.profiler._funding_rpc import (
    USDC_BRIDGED,
    USDC_NATIVE,
    TransferLogScanner,
    parse_transfer_log,
)
from polymarket_insider_tracker.storage.models import ProxyFundingModel

if TYPE_CHECKING:
    from polymarket_insider_tracker.ingestor.archive.wallet_creation import CreationResolveResult
    from polymarket_insider_tracker.profiler.rpc_handle import Web3Handle

__all__ = [
    "CreationCodeScanner",
    "FUNDING_TOKEN_NATIVE_USDC",
    "FUNDING_TOKEN_PUSD",
    "FUNDING_TOKEN_USDC_E",
    "InboundTransfer",
    "POLYMARKET_PROTOCOL_CONTRACTS",
    "WRITER_SCHEMA",
    "attach_block_times",
    "build_transfer_funding_runner",
    "clear_block_timestamp_cache",
    "funding_payload_has_protocol_funder",
    "funding_scan_hosts",
    "funding_token_label",
    "install_polygon_poa_middleware",
    "is_external_inbound",
    "lookup_funding_from_transfers",
    "timestamp_seconds",
    "transfers_to_funding_result",
]

logger = logging.getLogger(__name__)

_TOPIC_ADDR_OFFSET = 12
_POLYGON_BLOCK_SECONDS = 2
# Polygon has never averaged slower than this over a funding lookback.
_SLOWEST_BLOCK_SECONDS = 3
_CREATION_BLOCK_PROBES = 3
_CREATION_BLOCK_MARGIN = 100
WRITER_SCHEMA = "transfer_logs_v4"
# One external deposit from each end of the window. Protocol payouts do not count.
_ENDPOINT_LIMIT = 1
# RPC kept back from the log walk for the funding route and two deposit clocks.
_FOLLOW_UP_RPC_RESERVE = 3
# Process-local eth_getBlock timestamps for funding clocks (same block → one RPC).
_BLOCK_TS_CACHE: dict[int, int] = {}
_BLOCK_TS_CACHE_MAX = 4096
CAPITAL_KIND_EXTERNAL = "external"
CAPITAL_KIND_PROTOCOL_ONLY = "protocol_only"
CAPITAL_KIND_NO_USDC = "no_usdc_in_window"
FUNDING_TOKEN_USDC_E = "USDC.e"
FUNDING_TOKEN_NATIVE_USDC = "native USDC"
FUNDING_TOKEN_PUSD = "pUSD"
_TOKEN_LABELS = {
    USDC_BRIDGED.lower(): FUNDING_TOKEN_USDC_E,
    USDC_NATIVE.lower(): FUNDING_TOKEN_NATIVE_USDC,
    PUSD: FUNDING_TOKEN_PUSD,
}


def funding_payload_has_protocol_funder(payload: object | None) -> bool:
    """True when payload first/last funder is a Polymarket protocol contract."""
    mapping = json_object(payload)
    if mapping is None:
        return False
    for key in ("first_funder", "last_funder"):
        funder = mapping.get(key)
        if isinstance(funder, str) and funder.lower() in POLYMARKET_PROTOCOL_CONTRACTS:
            return True
    return False


def funding_token_label(token: str) -> str | None:
    """Map a scanned collateral contract to the locked Data.md display label."""
    return _TOKEN_LABELS.get(token.lower())


def _first_funding_token_fields(first: InboundTransfer) -> dict[str, str]:
    label = funding_token_label(first.token)
    if label is None:
        return {}
    return {"first_funding_token": label}


@dataclass(frozen=True)
class _GenesisBound:
    created_at: datetime | None
    creation_block: int | None
    from_block: int | str
    creation_in_window: bool
    exactness_reason: str


@dataclass(frozen=True)
class _ScanChunk:
    transfers: list[InboundTransfer]
    truncated: bool
    pruned: bool
    covered_from_block: int | None
    covered_full: bool = False
    failure: str | None = None


def build_transfer_funding_runner(
    rpc_url: str,
    *,
    fallback_rpc_url: str | None = None,
    max_lookback_blocks: int | None = None,
    logs_rpc_url: str | None = None,
) -> _ClosableFundingRunner:
    """Build an archive funding runner over a lightweight AsyncWeb3 Transfer scanner.

    ``eth_getLogs`` prefers a non-Alchemy endpoint when ``fallback_rpc_url`` is set
    (see :func:`select_funding_logs_rpc_url`) to spare Alchemy compute units.
    Creation ``eth_getCode`` and its block timestamp stay on ``rpc_url``.
    """
    from polymarket_insider_tracker.profiler._funding_rpc import DEFAULT_MAX_LOOKBACK_BLOCKS

    lookback = DEFAULT_MAX_LOOKBACK_BLOCKS if max_lookback_blocks is None else max_lookback_blocks
    scanner, creation = funding_scan_hosts(
        rpc_url, fallback_rpc_url, max_lookback_blocks=lookback, logs_rpc_url=logs_rpc_url
    )
    return _ClosableFundingRunner(scanner, creation)


def _rpc_host_label(url: str) -> str:
    """Short host label for ops logs (no credential path)."""
    from urllib.parse import urlparse

    host = urlparse(url).hostname
    return host or "unknown"


def funding_scan_hosts(
    rpc_url: str,
    fallback_rpc_url: str | None,
    *,
    max_lookback_blocks: int,
    logs_rpc_url: str | None = None,
) -> tuple[TransferLogScanner, TransferLogScanner]:
    """Log scans may leave Alchemy. Creation code search stays on the primary URL."""
    from polymarket_insider_tracker.ingestor.archive.funding_logs_endpoint import (
        select_funding_logs_rpc_url,
    )

    logs_url = select_funding_logs_rpc_url(rpc_url, fallback_rpc_url, dedicated=logs_rpc_url)
    logger.info(
        "funding_logs_rpc selected host=%s alchemy_primary=%s",
        _rpc_host_label(logs_url),
        "alchemy.com" in rpc_url.lower(),
    )
    scanner = _scanner_for_rpc(logs_url, max_lookback_blocks=max_lookback_blocks)
    if logs_url == rpc_url:
        return scanner, scanner
    logger.info("funding_creation_rpc selected host=%s", _rpc_host_label(rpc_url))
    creation = _scanner_for_rpc(rpc_url, max_lookback_blocks=max_lookback_blocks)
    return scanner, creation


def _scanner_for_rpc(rpc_url: str, *, max_lookback_blocks: int) -> TransferLogScanner:
    from web3 import AsyncWeb3

    w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(rpc_url))
    install_polygon_poa_middleware(w3)
    return TransferLogScanner(
        _LightweightRpcHost(w3, provider_label=_rpc_host_label(rpc_url)),
        max_lookback_blocks=max_lookback_blocks,
    )


class _ClosableFundingRunner:
    """Funding lookup runner that owns and closes its AsyncHTTPProvider sessions."""

    def __init__(self, scanner: TransferLogScanner, creation: TransferLogScanner) -> None:
        self._scanner = scanner
        self._creation = creation

    async def __call__(self, context: ArmContext) -> FundingLookupResult:
        return await lookup_funding_from_transfers(
            context, scanner=self._scanner, creation=self._creation
        )

    async def aclose(self) -> None:
        await _close_scanner(self._scanner)
        if self._creation is not self._scanner:
            await _close_scanner(self._creation)


async def _close_scanner(scanner: TransferLogScanner) -> None:
    close = getattr(scanner.polygon_client, "aclose", None)
    if not callable(close):
        return
    result = close()
    if inspect.isawaitable(result):
        await result


def install_polygon_poa_middleware(w3: object) -> None:
    """Enable eth_getBlock on Polygon (POA extraData > 32 bytes)."""
    from web3.middleware import ExtraDataToPOAMiddleware

    onion = getattr(w3, "middleware_onion", None)
    if onion is None:
        return
    onion.inject(ExtraDataToPOAMiddleware, layer=0)


class _LightweightRpcHost:
    """Minimal host satisfying TransferLogScanner without Redis PolygonClient."""

    def __init__(self, w3: Web3Handle, *, provider_label: str = "funding") -> None:
        self._w3 = w3
        self.provider_label = provider_label
        self.guard = shared_log_provider_guard(provider_label)

    async def acquire_rate_limit(self) -> None:
        await self.guard.acquire()

    def select_web3(self) -> Web3Handle:
        return self._w3

    async def aclose(self) -> None:
        from polymarket_insider_tracker.profiler.rpc_close import disconnect_web3

        await disconnect_web3(self._w3)


async def lookup_funding_from_transfers(
    context: ArmContext,
    *,
    scanner: TransferLogScanner,
    creation: TransferLogScanner | None = None,
    guard: LogProviderGuard | None = None,
) -> FundingLookupResult:
    """Scan collateral Transfer logs; exact only when creation-backed empty-prefix walk.

    ``creation`` is the host for ``eth_getCode`` and the creation-block timestamp.
    It defaults to ``scanner``. Callers that move log scans off Alchemy pass the
    primary endpoint here so historical code search does not follow the logs.
    """
    prior = await _prior_funding(context)
    provider = guard or _guard_for(scanner)
    if provider.is_open():
        return _paused_result(prior, scanner)
    creation_result = await _ensure_wallet_created_at(context, creation or scanner, prior)
    created = creation_result.wallet_created_at
    anchor = await _scan_anchor(context, scanner, provider)
    bound = await _genesis_bound(context, scanner, anchor, creation_result)
    window = _ScanWindow(context, scanner, provider, bound, anchor)
    first_pass, last_pass = await window.walk()
    inbound = _merge_inbounds(first_pass.transfers, last_pass.transfers)
    truncated = first_pass.truncated or last_pass.truncated
    pruned = first_pass.pruned or last_pass.pruned
    result = transfers_to_funding_result(
        inbound,
        truncated=truncated,
        pruned=pruned,
        genesis_bound=_iso(bound.created_at),
        creation_block=bound.creation_block,
        covered_from_block=first_pass.covered_from_block,
        creation_in_window=bound.creation_in_window,
        exactness_reason=bound.exactness_reason,
    )
    result = _with_created_at(result, created)
    result = _with_prior_identity(result, prior)
    result = preserve_curated_first_fund(result, prior)
    _remember_log_timestamps(inbound)
    await _attach_funding_route(result.payload, window.inflows, context.ledger)
    await attach_block_times(result.payload, scanner=scanner, ledger=context.ledger)
    result.payload["creation_reason"] = creation_result.reason
    result.payload.update(window.proof(first_pass.failure or last_pass.failure))
    return result


def _guard_for(scanner: TransferLogScanner) -> LogProviderGuard:
    guard = getattr(scanner.polygon_client, "guard", None)
    if isinstance(guard, LogProviderGuard):
        return guard
    return shared_log_provider_guard("funding")


def _paused_result(
    prior: ProxyFundingModel | None, scanner: TransferLogScanner
) -> FundingLookupResult:
    """Record that scans are paused while the log provider is failing."""
    logger.warning("funding log scans paused cause=%s", CIRCUIT_OPEN)
    result = transfers_to_funding_result([], truncated=True)
    result.payload["scan_failure"] = CIRCUIT_OPEN
    result.payload["lookback_blocks"] = scanner.max_lookback_blocks
    return _with_prior_identity(preserve_curated_first_fund(result, prior), prior)


def _remember_log_timestamps(rows: Sequence[InboundTransfer]) -> None:
    for row in rows:
        if row.block_timestamp is not None:
            _store_block_timestamp(row.block_number, row.block_timestamp)


def _with_created_at(result: FundingLookupResult, created: datetime | None) -> FundingLookupResult:
    if created is None:
        return result
    return FundingLookupResult(
        status=result.status,
        funding_source=result.funding_source,
        first_funding_exact=result.first_funding_exact,
        payload=result.payload,
        owner_address=result.owner_address,
        first_funder=result.first_funder,
        first_funded_at=result.first_funded_at,
        last_funder=result.last_funder,
        last_deposit_at=result.last_deposit_at,
        last_deposit_usdc=result.last_deposit_usdc,
        wallet_created_at=created,
        wallet_type=result.wallet_type,
    )


def transfers_to_funding_result(
    transfers: Sequence[InboundTransfer],
    *,
    truncated: bool,
    pruned: bool = False,
    genesis_bound: str | None = None,
    creation_block: int | None = None,
    covered_from_block: int | None = None,
    creation_in_window: bool = False,
    exactness_reason: str = "lookback_only",
) -> FundingLookupResult:
    """Build funding result; ``first_funder`` stays external-only (S-028).

    Protocol settlement inbounds are retained as sidecar evidence
    (``funding_capital_kind`` / protocol counts) so protocol-only wallets are
    not indistinguishable from a true empty lookback.
    """
    ordered = sorted(transfers, key=lambda row: (row.block_number, row.tx_hash))
    external, protocol = _split_inbound_kinds(ordered)
    kind = _capital_kind(external=external, protocol=protocol)
    exact = _exactness(
        has_inbound=bool(external),
        truncated=truncated,
        pruned=pruned,
        genesis_bound=genesis_bound,
        creation_block=creation_block,
        creation_in_window=creation_in_window,
    )
    reason = _reason_for(
        exact=exact,
        has_inbound=bool(external),
        has_protocol=bool(protocol),
        truncated=truncated,
        pruned=pruned,
        genesis_bound=genesis_bound,
        creation_in_window=creation_in_window,
        fallback=exactness_reason,
    )
    proof = _base_proof(
        external=external,
        protocol=protocol,
        kind=kind,
        truncated=truncated,
        pruned=pruned,
        genesis_bound=genesis_bound,
        creation_block=creation_block,
        covered_from_block=covered_from_block,
        creation_in_window=creation_in_window,
        exactness_reason=reason,
    )
    if not external:
        status = "partial" if truncated or pruned else "miss"
        return FundingLookupResult(
            status=status,
            funding_source="transfer_logs",
            first_funding_exact=False if truncated or pruned else None,
            payload=proof,
        )
    first = external[0]
    last = external[-1]
    proof.update(
        {
            "first_funder": first.funder,
            "first_funded_block": first.block_number,
            "first_funded_tx_hash": first.tx_hash,
            "first_funding_usdc": str(first.amount_usdc),
            "last_funder": last.funder,
            "last_funded_block": last.block_number,
            "last_deposit_usdc": str(last.amount_usdc),
            "observed_at": datetime.now(UTC).isoformat(),
            **_first_funding_token_fields(first),
        }
    )
    if first.route is not None:
        proof["funding_route"] = first.route
    return FundingLookupResult(
        status="partial" if truncated or pruned else "hit",
        funding_source="transfer_logs",
        first_funding_exact=exact,
        payload=proof,
        first_funder=first.funder,
        last_funder=last.funder,
        last_deposit_usdc=str(last.amount_usdc),
    )


def _split_inbound_kinds(
    ordered: Sequence[InboundTransfer],
) -> tuple[list[InboundTransfer], list[InboundTransfer]]:
    external: list[InboundTransfer] = []
    protocol: list[InboundTransfer] = []
    for row in ordered:
        if not is_external_inbound(row, max_block=None):
            protocol.append(row)
        else:
            external.append(row)
    return external, protocol


def _capital_kind(
    *, external: Sequence[InboundTransfer], protocol: Sequence[InboundTransfer]
) -> str:
    if external:
        return CAPITAL_KIND_EXTERNAL
    if protocol:
        return CAPITAL_KIND_PROTOCOL_ONLY
    return CAPITAL_KIND_NO_USDC


def _base_proof(
    *,
    external: Sequence[InboundTransfer],
    protocol: Sequence[InboundTransfer],
    kind: str,
    truncated: bool,
    pruned: bool,
    genesis_bound: str | None,
    creation_block: int | None,
    covered_from_block: int | None,
    creation_in_window: bool,
    exactness_reason: str,
) -> dict[str, object]:
    proof: dict[str, object] = {
        "writer": "transfer_logs",
        "writer_schema": WRITER_SCHEMA,
        "inbound_count": len(external),
        "external_inbound_count": len(external),
        "protocol_inbound_count": len(protocol),
        "has_external_inbound": bool(external),
        "has_protocol_inbound": bool(protocol),
        "funding_capital_kind": kind,
        "truncated": truncated,
        "pruned": pruned,
        "genesis_bound": genesis_bound,
        "creation_block": creation_block,
        "covered_from_block": covered_from_block,
        "creation_in_window": creation_in_window,
        "exactness_reason": exactness_reason,
    }
    if protocol:
        first_p, last_p = protocol[0], protocol[-1]
        proof["first_protocol_funder"] = first_p.funder
        proof["last_protocol_funder"] = last_p.funder
        proof["first_protocol_funded_block"] = first_p.block_number
        proof["last_protocol_funded_block"] = last_p.block_number
    return proof


def _exactness(
    *,
    has_inbound: bool,
    truncated: bool,
    pruned: bool,
    genesis_bound: str | None,
    creation_block: int | None,
    creation_in_window: bool,
) -> bool:
    if not has_inbound or truncated or pruned:
        return False
    if genesis_bound is None or creation_block is None:
        return False
    return creation_in_window


def _reason_for(
    *,
    exact: bool,
    has_inbound: bool,
    has_protocol: bool = False,
    truncated: bool,
    pruned: bool,
    genesis_bound: str | None,
    creation_in_window: bool,
    fallback: str,
) -> str:
    checks: tuple[tuple[bool, str], ...] = (
        (exact, "genesis_empty_prefix"),
        (truncated, "truncated"),
        (pruned, "pruned_history"),
        (not has_inbound and has_protocol, "protocol_only_inbound"),
        (genesis_bound is None, "missing_wallet_created_at"),
        (not creation_in_window, "creation_outside_lookback"),
        (not has_inbound, "no_inbound"),
    )
    for matched, reason in checks:
        if matched:
            return reason
    return fallback


class _ScanWindow:
    """One wallet's collateral walk over the lookback ending at the fill's block."""

    def __init__(
        self,
        context: ArmContext,
        scanner: TransferLogScanner,
        guard: LogProviderGuard,
        bound: _GenesisBound,
        anchor: _Head | None,
    ) -> None:
        self._context = context
        self._scanner = scanner
        self._guard = guard
        self._anchor = anchor
        self._read: dict[tuple[int, int], list[InboundTransfer]] = {}
        self.inflows = InflowClassifier(
            scanner.polygon_client,
            guard,
            wallet=str(context.trade.proxy_wallet),
            charge=self._charge,
        )
        self._end = 0 if anchor is None else anchor.number
        self._start = _window_start(bound.from_block, self._end, scanner.max_lookback_blocks)

    async def walk(self) -> tuple[_ScanChunk, _ScanChunk]:
        if self._anchor is None:
            failed = _ScanChunk([], True, False, None, failure="head_unresolved")
            return failed, failed
        ranges = _chunk_ranges(self._start, self._end, self._scanner.chunk_size_blocks)
        first = await self._pass(ranges, newest_first=False)
        if first.covered_full or first.failure is not None or first.pruned:
            return first, first
        last = await self._pass(ranges[::-1], newest_first=True)
        return first, last

    async def _pass(self, ranges: list[tuple[int, int]], *, newest_first: bool) -> _ScanChunk:
        state = _WalkState([])
        for index, bounds in enumerate(ranges):
            rows = await self._classified(state, bounds, newest_first=newest_first)
            if rows is None:
                state.covered_full = False
                break
            if _absorb_rows(state, rows, limit=_ENDPOINT_LIMIT, newest_first=newest_first):
                _close_early_stop(state, index, len(ranges))
                break
        return state.to_chunk(self._start)

    async def _classified(
        self, state: _WalkState, bounds: tuple[int, int], *, newest_first: bool
    ) -> list[InboundTransfer] | None:
        rows = await self._rows(state, bounds)
        if rows is None:
            return None
        classified = await self.inflows.classify_until_deposit(rows, newest_first=newest_first)
        return self._or_fail(state, classified)

    def _or_fail(
        self, state: _WalkState, rows: list[InboundTransfer] | None
    ) -> list[InboundTransfer] | None:
        failure = self.inflows.failure
        if rows is None and failure is not None:
            _chunk_usable(state, failure, failure.covered_to)
        return rows

    async def _rows(
        self, state: _WalkState, bounds: tuple[int, int]
    ) -> list[InboundTransfer] | None:
        cached = self._read.get(bounds)
        if cached is not None:
            return cached
        if self._context.ledger.wall_exhausted():
            state.fail("wall_budget")
            return None
        chunk = await fetch_collateral_chunk(
            self._scanner.polygon_client,
            self._guard,
            wallet=str(self._context.trade.proxy_wallet),
            tokens=COLLATERAL_TOKENS,
            from_block=bounds[0],
            to_block=bounds[1],
            charge=self._charge,
            at_head=bounds[1] == self._end,
        )
        if not _chunk_usable(state, chunk, bounds[1]):
            return None
        rows = self._at_or_before_fill(_collateral_transfers(chunk.logs))
        filtered = self._or_fail(state, await self.inflows.prefilter(rows))
        if filtered is not None:
            self._read[bounds] = filtered
        return filtered

    def _at_or_before_fill(self, rows: list[InboundTransfer]) -> list[InboundTransfer]:
        """Drop deposits after the fill when the anchor block was estimated."""
        if self._context.trade.block_number is not None or self._anchor is None:
            return rows
        fill = self._anchor.timestamp
        return [row for row in rows if row.block_timestamp is None or row.block_timestamp <= fill]

    def _charge(self) -> bool:
        ledger = self._context.ledger
        reserve = _FOLLOW_UP_RPC_RESERVE if ledger.rpc_cap > 4 * _FOLLOW_UP_RPC_RESERVE else 0
        if not ledger.can_spend_rpc(1 + reserve):
            return False
        ledger.spend_rpc(1)
        return True

    def proof(self, failure: str | None) -> dict[str, object]:
        proof: dict[str, object] = {"lookback_blocks": self._scanner.max_lookback_blocks}
        if self._anchor is not None:
            proof["covered_to_block"] = self._end
        if failure is not None:
            proof["scan_failure"] = failure
        return proof


def _window_start(from_block: int | str, end: int, lookback: int) -> int:
    floor = max(0, end - lookback)
    if isinstance(from_block, int) and from_block > 0:
        return min(max(floor, from_block), end)
    return floor


def _chunk_usable(state: _WalkState, chunk: LogChunk, requested_end: int) -> bool:
    if chunk.pruned:
        state.pruned = True
        state.failure = "pruned_history"
        return False
    if chunk.failure is not None:
        logger.warning("eth_getLogs chunk ending %d failed cause=%s", requested_end, chunk.failure)
        state.fail(chunk.failure)
        return False
    if chunk.covered_to < requested_end:
        state.fail("unindexed_tip")
        return False
    return True


def _collateral_transfers(logs: list[dict[str, object]]) -> list[InboundTransfer]:
    rows: list[InboundTransfer] = []
    for log in logs:
        token = str(log.get("address", ""))
        row = _inbound_from_log(log, token) if funding_token_label(token) else None
        if row is not None:
            rows.append(row)
    return rows


@dataclass
class _WalkState:
    transfers: list[InboundTransfer]
    external_count: int = 0
    truncated: bool = False
    pruned: bool = False
    covered_full: bool = True
    quota_left_logs: bool = False
    failure: str | None = None

    def fail(self, cause: str) -> None:
        self.truncated = True
        self.failure = cause

    def to_chunk(self, start: int) -> _ScanChunk:
        complete = self.covered_full and not self.truncated and not self.pruned
        return _ScanChunk(
            self.transfers, self.truncated, self.pruned, start, complete, self.failure
        )


def _chunk_ranges(start: int, end: int, chunk_size: int) -> list[tuple[int, int]]:
    size = max(1, chunk_size)
    ranges: list[tuple[int, int]] = []
    cursor = start
    while cursor <= end:
        chunk_end = min(cursor + size - 1, end)
        ranges.append((cursor, chunk_end))
        cursor = chunk_end + 1
    return ranges


def _close_early_stop(state: _WalkState, index: int, count: int) -> None:
    if state.quota_left_logs or index < count - 1:
        state.covered_full = False


def _absorb_rows(
    state: _WalkState, rows: list[InboundTransfer], *, limit: int, newest_first: bool
) -> bool:
    added, unseen = _consume_chunk(
        rows,
        newest_first=newest_first,
        remaining=limit - state.external_count,
    )
    state.transfers.extend(added)
    state.external_count += _external_kept(added)
    if unseen:
        state.quota_left_logs = True
        return True
    return state.external_count >= limit


def _consume_chunk(
    rows: list[InboundTransfer], *, newest_first: bool, remaining: int
) -> tuple[list[InboundTransfer], bool]:
    ordered = sorted(rows, key=lambda row: (row.block_number, row.tx_hash), reverse=newest_first)
    return _keep_until_external(ordered, remaining)


def _keep_until_external(
    ordered: list[InboundTransfer], remaining: int
) -> tuple[list[InboundTransfer], bool]:
    kept: list[InboundTransfer] = []
    for row in ordered:
        if not is_external_inbound(row, max_block=None):
            kept.append(row)
            continue
        if remaining <= 0:
            return kept, True
        kept.append(row)
        remaining -= 1
    return kept, False


def _external_kept(rows: list[InboundTransfer]) -> int:
    return sum(1 for row in rows if is_external_inbound(row, max_block=None))


async def _ensure_wallet_created_at(
    context: ArmContext,
    scanner: TransferLogScanner,
    prior: ProxyFundingModel | None,
) -> CreationResolveResult:
    """Resolve on-chain creation time when prior dim lacks wallet_created_at (D-002)."""
    from polymarket_insider_tracker.ingestor.archive.wallet_creation import (
        CreationResolveResult,
        resolve_wallet_created_at,
    )

    if prior is not None and prior.wallet_created_at is not None:
        return CreationResolveResult(prior.wallet_created_at, None, "prior_dim")
    resolved = await resolve_wallet_created_at(
        CreationCodeScanner(scanner),
        proxy_wallet=str(context.trade.proxy_wallet),
        ledger=context.ledger,
    )
    if resolved.wallet_created_at is None:
        logger.info(
            "wallet_created_at unresolved wallet=%s reason=%s",
            str(context.trade.proxy_wallet)[:12],
            resolved.reason,
        )
    return resolved


async def _genesis_bound(
    context: ArmContext,
    scanner: TransferLogScanner,
    anchor: _Head | None,
    creation: CreationResolveResult,
) -> _GenesisBound:
    created = creation.wallet_created_at
    if created is None:
        return _GenesisBound(None, None, 0, False, "missing_wallet_created_at")
    if anchor is None:
        return _GenesisBound(created, None, 0, False, "head_unresolved")
    lookback = scanner.max_lookback_blocks
    block = creation.creation_block
    if block is None:
        block = await _block_at_or_before(scanner, context.ledger, created, anchor, lookback)
    if block is None:
        return _GenesisBound(created, None, 0, False, "creation_outside_lookback")
    return _bound_in_lookback(created, block, anchor.number, lookback)


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


async def _block_at_or_before(
    scanner: TransferLogScanner,
    ledger: BudgetLedger,
    created: datetime,
    anchor: _Head,
    lookback: int,
) -> int | None:
    """A block whose timestamp is at or before ``created``, from measured block time."""
    target = int(_utc(created).timestamp())
    floor = max(0, anchor.number - lookback)
    if anchor.timestamp - target > lookback * _SLOWEST_BLOCK_SECONDS:
        return floor - 1
    floor_ts = await _block_timestamp(scanner, floor, ledger)
    if floor_ts is None:
        return None
    if target < floor_ts:
        return floor - 1
    rate = (anchor.number - floor) / max(1, anchor.timestamp - floor_ts)
    return await _step_back_to(scanner, ledger, target, floor, floor_ts, rate)


async def _step_back_to(
    scanner: TransferLogScanner,
    ledger: BudgetLedger,
    target: int,
    floor: int,
    floor_ts: int,
    rate: float,
) -> int | None:
    block = floor + int((target - floor_ts) * rate)
    for _ in range(_CREATION_BLOCK_PROBES):
        block = max(floor, block - _CREATION_BLOCK_MARGIN)
        stamp = await _block_timestamp(scanner, block, ledger)
        if stamp is None:
            return None
        if stamp <= target:
            return block
        block -= int((stamp - target) * rate) + 1
    return floor


async def _scan_anchor(
    context: ArmContext, scanner: TransferLogScanner, guard: LogProviderGuard
) -> _Head | None:
    """End the scan at the fill's block, estimating it from head when unknown."""
    trade_ts = context.trade.trade_ts
    stamp = int((trade_ts if trade_ts.tzinfo else trade_ts.replace(tzinfo=UTC)).timestamp())
    if context.trade.block_number is not None:
        return _Head(int(context.trade.block_number), stamp)
    head = await _head_block(scanner, context.ledger)
    if head is None:
        guard.record_failure()
        return None
    blocks_ago = max(0, head.timestamp - stamp) // _POLYGON_BLOCK_SECONDS
    return _Head(max(0, head.number - blocks_ago), stamp)


def _bound_in_lookback(
    created: datetime, block: int, head_number: int, lookback: int
) -> _GenesisBound:
    window_start = max(0, head_number - lookback)
    if block < window_start:
        return _GenesisBound(created, block, 0, False, "creation_outside_lookback")
    return _GenesisBound(created, block, block, True, "genesis_candidate")


class CreationCodeScanner:
    """Adapt TransferLogScanner host to wallet_creation.CodePresenceScanner."""

    def __init__(self, scanner: TransferLogScanner) -> None:
        self._scanner = scanner

    async def head_block(self) -> tuple[int, int] | None:
        try:
            w3 = self._scanner.polygon_client.select_web3()
            number = int(await w3.eth.block_number)
            block = await w3.eth.get_block(number)
        except Exception as exc:
            logger.warning("creation head RPC failed err=%s", type(exc).__name__)
            return None
        ts = timestamp_seconds(block)
        if ts is None:
            return None
        return number, ts

    async def has_code(self, address: str, block_number: int) -> bool | None:
        from polymarket_insider_tracker.ingestor.archive.evm_ids import checksum_evm_address

        checksum = checksum_evm_address(address)
        if checksum is None:
            logger.warning("creation get_code invalid_address raw=%s", str(address)[:18])
            return None
        try:
            w3 = self._scanner.polygon_client.select_web3()
            code = await w3.eth.get_code(checksum, block_number)
        except Exception as exc:
            logger.warning("creation get_code failed err=%s", type(exc).__name__)
            return None
        return len(code) > 0

    async def block_timestamp(self, block_number: int) -> int | None:
        try:
            w3 = self._scanner.polygon_client.select_web3()
            block = await w3.eth.get_block(block_number)
        except Exception as exc:
            logger.warning("creation block ts failed err=%s", type(exc).__name__)
            return None
        return timestamp_seconds(block)


@dataclass(frozen=True)
class _Head:
    number: int
    timestamp: int


async def _head_block(scanner: TransferLogScanner, ledger: BudgetLedger) -> _Head | None:
    if not ledger.can_spend_rpc():
        return None
    ledger.spend_rpc(1)
    try:
        w3 = scanner.polygon_client.select_web3()
        number = int(await w3.eth.block_number)
        block = await w3.eth.get_block(number)
    except Exception as exc:
        logger.warning("funding head block RPC failed err=%s", type(exc).__name__)
        return None
    ts = timestamp_seconds(block)
    if ts is None:
        return None
    return _Head(number, ts)


async def _prior_funding(context: ArmContext) -> ProxyFundingModel | None:
    result = await context.session.execute(
        select(ProxyFundingModel)
        .where(ProxyFundingModel.proxy_wallet == context.trade.proxy_wallet)
        .order_by(ProxyFundingModel.known_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _with_prior_identity(
    result: FundingLookupResult, prior: ProxyFundingModel | None
) -> FundingLookupResult:
    if prior is None:
        return result
    return FundingLookupResult(
        status=result.status,
        funding_source=result.funding_source,
        first_funding_exact=result.first_funding_exact,
        payload=result.payload,
        owner_address=result.owner_address or prior.owner_address,
        first_funder=result.first_funder,
        first_funded_at=result.first_funded_at,
        last_funder=result.last_funder,
        last_deposit_at=result.last_deposit_at,
        last_deposit_usdc=result.last_deposit_usdc,
        wallet_created_at=result.wallet_created_at or prior.wallet_created_at,
        wallet_type=result.wallet_type or prior.wallet_type,
    )


async def _attach_funding_route(
    payload: dict[str, object], inflows: InflowClassifier, ledger: BudgetLedger
) -> None:
    """Classify a preserved curated first deposit that this scan did not read."""
    from polymarket_insider_tracker.ingestor.archive.evm_ids import normalize_tx_hash

    tx_hash = normalize_tx_hash(payload.get("first_funded_tx_hash"))
    funder = payload.get("first_funder")
    if tx_hash is None or not isinstance(funder, str) or "funding_route" in payload:
        return
    route = await inflows.route_of(tx_hash, funder, lambda: _spend_one(ledger))
    if route is not None:
        payload["funding_route"] = route


def _spend_one(ledger: BudgetLedger) -> bool:
    if not ledger.can_spend_rpc():
        return False
    ledger.spend_rpc(1)
    return True


def _merge_inbounds(
    first: Sequence[InboundTransfer], last: Sequence[InboundTransfer]
) -> list[InboundTransfer]:
    by_tx: dict[str, InboundTransfer] = {}
    for row in (*first, *last):
        kept = by_tx.get(row.tx_hash)
        if kept is None or not is_external_inbound(kept, max_block=None):
            by_tx[row.tx_hash] = row
    return list(by_tx.values())


class BlockLookupEth(Protocol):
    """``eth_getBlock`` surface used when attaching funding clocks."""

    @abstractmethod
    def get_block(self, block_identifier: int) -> Awaitable[Mapping[str, object]]:
        """The block numbered ``block_identifier``."""


class BlockLookupWeb3(Protocol):
    """A web3 handle that can read blocks."""

    @property
    @abstractmethod
    def eth(self) -> BlockLookupEth:
        """The ``eth`` namespace."""


class BlockLookupHost(Protocol):
    """A host that selects the web3 handle for block timestamps."""

    @abstractmethod
    def select_web3(self) -> BlockLookupWeb3:
        """Return the handle that serves ``eth_getBlock``."""


class BlockTimestampScanner(Protocol):
    """Scanner surface ``attach_block_times`` needs: a host that can read blocks."""

    @property
    @abstractmethod
    def polygon_client(self) -> BlockLookupHost:
        """Host used for ``eth_getBlock``."""


async def attach_block_times(
    payload: dict[str, object], *, scanner: BlockTimestampScanner, ledger: BudgetLedger
) -> None:
    for block_key, clock_key in (
        ("first_funded_block", "first_funded_at"),
        ("last_funded_block", "last_deposit_at"),
    ):
        block = _block_missing_clock(payload, block_key, clock_key)
        if block is None:
            continue
        ts = await _block_timestamp(scanner, block, ledger)
        if ts is not None:
            payload[clock_key] = datetime.fromtimestamp(ts, tz=UTC).isoformat()


def _block_missing_clock(payload: dict[str, object], block_key: str, clock_key: str) -> int | None:
    block = payload.get(block_key)
    if not isinstance(block, int) or payload.get(clock_key) is not None:
        return None
    return block


async def _block_timestamp(
    scanner: BlockTimestampScanner, block_number: int, ledger: BudgetLedger
) -> int | None:
    cached = _BLOCK_TS_CACHE.get(block_number)
    if cached is not None:
        return cached
    if not ledger.can_spend_rpc():
        return None
    ledger.spend_rpc(1)
    try:
        w3 = scanner.polygon_client.select_web3()
        block = await w3.eth.get_block(block_number)
    except Exception as exc:
        logger.warning(
            "funding block timestamp RPC failed block=%s err=%s",
            block_number,
            type(exc).__name__,
        )
        return None
    ts = timestamp_seconds(block)
    if ts is not None:
        _store_block_timestamp(block_number, ts)
    return ts


def clear_block_timestamp_cache() -> None:
    """Drop process-local funding block timestamps."""
    _BLOCK_TS_CACHE.clear()


def _store_block_timestamp(block_number: int, timestamp: int) -> None:
    if len(_BLOCK_TS_CACHE) >= _BLOCK_TS_CACHE_MAX:
        clear_block_timestamp_cache()
    _BLOCK_TS_CACHE[block_number] = timestamp


def timestamp_seconds(block: object) -> int | None:
    mapping = json_object(block)
    raw = mapping.get("timestamp") if mapping is not None else getattr(block, "timestamp", None)
    return _int_seconds(raw)


def _int_seconds(raw: object) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        return _parsed_int(raw)
    return None


def _parsed_int(raw: str) -> int | None:
    try:
        return int(raw)
    except ValueError:
        return None


def _inbound_from_log(log: object, token: str) -> InboundTransfer | None:
    mapping = json_object(log)
    if mapping is None:
        return None
    try:
        fields = parse_transfer_log(mapping)
    except ValueError:
        return None
    funder = "0x" + fields.from_topic.hex()[_TOPIC_ADDR_OFFSET * 2 :]
    amount = Decimal(fields.amount) / Decimal(1_000_000)
    return InboundTransfer(
        funder=funder.lower(),
        amount_usdc=amount,
        block_number=fields.block_number,
        tx_hash="0x" + fields.tx_hash.hex(),
        token=token.lower(),
        block_timestamp=_log_timestamp(mapping.get("blockTimestamp")),
    )


def _log_timestamp(raw: object) -> int | None:
    if isinstance(raw, str) and raw.startswith("0x"):
        try:
            return int(raw, 16)
        except ValueError:
            return None
    return _int_seconds(raw)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC).isoformat()
    return value.isoformat()
