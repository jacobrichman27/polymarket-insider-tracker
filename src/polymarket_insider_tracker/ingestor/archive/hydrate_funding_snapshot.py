"""One hydrate/funding snapshot for Core and Useful on the same order-as-of contract."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.funding_sync import (
    SCAN_HORIZON_KEY,
    funding_payload_current,
    funding_payload_scan_incomplete,
)
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    funding_payload_has_protocol_funder,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.profiler._funding_rpc import DEFAULT_MAX_LOOKBACK_BLOCKS
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    ProxyFundingModel,
    TradeModel,
)

__all__ = [
    "FULLY_ENRICHED",
    "LIVE_AS_OF",
    "HydrateFundingSnapshot",
    "best_covering_funding",
    "bound_funding_dim",
    "closest_covering_wallet",
    "bound_hydrate_dim",
    "funding_arm_binds_payload",
    "hydrate_arm_binds_payload",
    "funding_as_of_trade",
    "funding_covers_fill",
    "funding_covers_trade",
    "latest_funding_row",
    "load_hydrate_funding_snapshot",
    "trade_arm_status",
    "wallet_as_of_trade",
    "wallet_covers_trade",
]

LIVE_AS_OF = "live_as_of"
FULLY_ENRICHED = "fully_enriched"
_NOT_ATTEMPTED = "not_attempted"
_FUNDING_TIERS = {"hit": 4, "partial": 3, "miss": 2}
_EMPTY_SCAN_STATUSES = frozenset({"miss", "ok"})
_LAST_DEPOSIT_KEYS = ("last_deposit_at", "last_funded_block", "last_funder")
_DEPOSIT_KEYS = (*_LAST_DEPOSIT_KEYS, "first_funded_at", "first_funded_block", "first_funder")
_POLYGON_BLOCK_SECONDS = 1.5


class HydrateFundingSnapshot(NamedTuple):
    """Bound arm statuses and dims for one featured snapshot pass.

    ``funding`` is the payload that survived the funding-status bind.
    ``identity`` is the latest funding row used for owner, wallet type,
    and creation. Fully-enriched identity does not require that bind
    and does not require the row's deposits to stop at the fill.
    """

    hydrate_status: str | None
    funding_status: str | None
    wallet: ArchiveWalletModel | None
    funding: ProxyFundingModel | None
    identity: ProxyFundingModel | None


async def load_hydrate_funding_snapshot(
    session: AsyncSession,
    trade: TradeModel,
    *,
    order_as_of_contract: str,
) -> HydrateFundingSnapshot:
    """Return the hydrate/funding snapshot Core and Useful must share."""
    if order_as_of_contract == LIVE_AS_OF:
        return _live_as_of_snapshot(trade)
    if order_as_of_contract != FULLY_ENRICHED:
        raise ValueError(f"unknown order_as_of_contract: {order_as_of_contract}")
    return await _fully_enriched_snapshot(session, trade)


def trade_arm_status(trade_status: str | None, dimension_status: str | None) -> str | None:
    """Prefer the trade row arm; fall back to dimension only when trade status is unset."""
    return trade_status or dimension_status


def funding_arm_binds_payload(status: str | None) -> bool:
    """Hit/partial/miss may attach proxy_funding when trade and dim agree."""
    return status in {"hit", "partial", "miss"}


def hydrate_arm_binds_payload(status: str | None) -> bool:
    """Only hydrate hit may attach wallet lifetime payload into Core."""
    return status == "hit"


def bound_hydrate_dim(
    wallet: ArchiveWalletModel | None, hyd_status: str | None
) -> tuple[ArchiveWalletModel | None, str | None]:
    """Attach wallet payload only when trade allows hit and latest dim is a full hit."""
    if not hydrate_arm_binds_payload(hyd_status) or wallet is None:
        return None, hyd_status
    if wallet.wallet_hydrate_status != "hit":
        return None, wallet.wallet_hydrate_status
    if wallet.lifetime_is_first_trade is None:
        # Trade stamped hit while dim is hit+null first-trade (S-027) — do not emit ok_null.
        return None, "partial"
    return wallet, hyd_status


def bound_funding_dim(
    funding: ProxyFundingModel | None, fund_status: str | None
) -> tuple[ProxyFundingModel | None, str | None]:
    """Attach funding dim when trade and latest dim agree on a bindable status.

    Hit/partial: require matching success class; drop protocol ``first_funder`` payloads
    (S-028). Miss: require agreed miss + current Transfer schema so creation/capital/
    genesis sidecars reach Core (soak14 Fail B) without leaking a later hit onto a miss
    trade (S-030).
    """
    if not funding_arm_binds_payload(fund_status) or funding is None:
        return None, fund_status
    if fund_status == "miss":
        return _bound_funding_miss_dim(funding, fund_status)
    if fund_status is None:
        return None, fund_status
    return _bound_funding_success_dim(funding, fund_status)


def _live_as_of_snapshot(trade: TradeModel) -> HydrateFundingSnapshot:
    """Receipt freeze: do not attach later wallet/funding dims."""
    return HydrateFundingSnapshot(
        hydrate_status=trade.wallet_hydrate_status or _NOT_ATTEMPTED,
        funding_status=trade.funding_lookup_status or _NOT_ATTEMPTED,
        wallet=None,
        funding=None,
        identity=None,
    )


async def _fully_enriched_snapshot(
    session: AsyncSession, trade: TradeModel
) -> HydrateFundingSnapshot:
    """Retrospective bind: trade arm first, covering dim only when classes match."""
    wallet = await wallet_as_of_trade(session, trade)
    funding = await funding_as_of_trade(session, trade)
    identity = await latest_funding_row(session, trade)
    hyd_status = trade_arm_status(
        trade.wallet_hydrate_status, None if wallet is None else wallet.wallet_hydrate_status
    )
    fund_status = trade_arm_status(
        trade.funding_lookup_status, None if funding is None else funding.funding_lookup_status
    )
    funding_bound, fund_status = bound_funding_dim(funding, fund_status)
    wallet_bound, hyd_status = bound_hydrate_dim(wallet, hyd_status)
    return HydrateFundingSnapshot(hyd_status, fund_status, wallet_bound, funding_bound, identity)


def _bound_funding_success_dim(
    funding: ProxyFundingModel, fund_status: str
) -> tuple[ProxyFundingModel | None, str | None]:
    if funding.funding_lookup_status not in {"hit", "partial"}:
        # S-030: stale trade hit must demote to the latest dim status (no payload).
        return None, funding.funding_lookup_status
    if funding_payload_has_protocol_funder(funding.payload):
        # Keep arm status; omit payload so Core stamps funding_hit_no_evidence (S-028).
        return None, fund_status
    return funding, fund_status


def _bound_funding_miss_dim(
    funding: ProxyFundingModel, fund_status: str
) -> tuple[ProxyFundingModel | None, str | None]:
    if funding.funding_lookup_status != "miss":
        # Trade miss must not attach a later hit/partial dim.
        return None, fund_status
    if not funding_payload_current(funding.payload):
        return None, fund_status
    if funding_payload_has_protocol_funder(funding.payload):
        return None, fund_status
    return funding, fund_status


async def wallet_as_of_trade(session: AsyncSession, trade: TradeModel) -> ArchiveWalletModel | None:
    """Closest covering wallet dim whose hydrate history stops at or before this fill."""
    result = await session.execute(
        select(ArchiveWalletModel)
        .where(ArchiveWalletModel.proxy_wallet == str(trade.proxy_wallet))
        .where(ArchiveWalletModel.event_horizon_at <= trade.trade_ts)
    )
    return closest_covering_wallet(result.scalars().all(), trade)


def closest_covering_wallet(
    rows: Iterable[ArchiveWalletModel], trade: TradeModel
) -> ArchiveWalletModel | None:
    """Closest covering hit, else the closest covering row; latest write breaks ties.

    Rows the hydrate arm cannot reuse rank last so an outdated hit does not
    hide a newer walk and trigger another walk on every fill.
    """
    covering = [row for row in rows if wallet_covers_trade(row, trade)]
    return max(covering, key=_wallet_rank, default=None)


def _wallet_rank(row: ArchiveWalletModel) -> tuple[int, datetime, datetime]:
    horizon = row.event_horizon_at or row.known_at
    return _wallet_tier(row), _as_utc(horizon), _as_utc(row.known_at)


def _wallet_tier(row: ArchiveWalletModel) -> int:
    from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import (
        hydrate_dim_blocks_reuse,
        hydrate_payload_current,
    )

    if not hydrate_payload_current(row.payload):
        return 0
    if hydrate_dim_blocks_reuse(row, can_upgrade=True):
        return 0
    return 2 if row.wallet_hydrate_status == "hit" else 1


async def funding_as_of_trade(session: AsyncSession, trade: TradeModel) -> ProxyFundingModel | None:
    """Best funding dim whose deposits are proven to stop at or before this fill."""
    result = await session.execute(
        select(ProxyFundingModel).where(ProxyFundingModel.proxy_wallet == str(trade.proxy_wallet))
    )
    return best_covering_funding(
        result.scalars().all(), trade_ts=trade.trade_ts, block_number=trade.block_number
    )


def best_covering_funding(
    rows: Iterable[ProxyFundingModel], *, trade_ts: datetime, block_number: int | None
) -> ProxyFundingModel | None:
    """Prefer a covering hit over empty or partial scans, then the latest write."""
    covering = [
        row
        for row in rows
        if funding_covers_fill(row, trade_ts=trade_ts, block_number=block_number)
    ]
    return max(covering, key=_funding_rank, default=None)


def _funding_rank(row: ProxyFundingModel) -> tuple[int, datetime]:
    return _funding_tier(row), _as_utc(row.known_at)


def _funding_tier(row: ProxyFundingModel) -> int:
    if funding_payload_has_protocol_funder(row.payload):
        return 0
    if not funding_payload_current(row.payload) and row.first_funding_exact is not True:
        return 1
    return _FUNDING_TIERS.get(row.funding_lookup_status, 2)


async def latest_funding_row(session: AsyncSession, trade: TradeModel) -> ProxyFundingModel | None:
    """Latest funding dim for retrospective identity, including later deposits."""
    result = await session.execute(
        select(ProxyFundingModel)
        .where(ProxyFundingModel.proxy_wallet == str(trade.proxy_wallet))
        .order_by(ProxyFundingModel.known_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def wallet_covers_trade(wallet: ArchiveWalletModel, trade: TradeModel) -> bool:
    """True when this wallet dim's walked horizon stops at or before the fill."""
    if wallet.event_horizon_at is None:
        return False
    return _as_utc(wallet.event_horizon_at) <= _as_utc(trade.trade_ts)


def funding_covers_trade(funding: ProxyFundingModel, trade: TradeModel) -> bool:
    """True when this funding dim does not include deposits after the fill."""
    return funding_covers_fill(funding, trade_ts=trade.trade_ts, block_number=trade.block_number)


def funding_covers_fill(
    funding: ProxyFundingModel,
    *,
    trade_ts: datetime,
    block_number: int | None,
) -> bool:
    """True when this funding dim proves its deposits stop at or before the fill.

    Rows with deposits need a deposit clock or block at or before the fill.
    Rows without deposits cover only when a complete scan ended at or before
    the fill and its lookback still overlaps the fill's lookback.
    """
    payload = json_object(funding.payload)
    if payload is None:
        return False
    fill = _Fill(_as_utc(trade_ts), None if block_number is None else int(block_number))
    if _after_fill(payload, "last_protocol_funded_block", fill):
        return False
    if _has_deposits(funding, payload):
        return _deposits_stop_at_fill(payload, fill)
    return _empty_scan_covers(funding, payload, fill)


class _Fill(NamedTuple):
    trade_ts: datetime
    block_number: int | None


def _after_fill(payload: dict[str, object], key: str, fill: _Fill) -> bool:
    block = _coerce_int(payload.get(key))
    if block is None or fill.block_number is None:
        return False
    return block > fill.block_number


def _has_deposits(funding: ProxyFundingModel, payload: dict[str, object]) -> bool:
    if funding.funding_lookup_status == "hit":
        return True
    return any(payload.get(key) is not None for key in _DEPOSIT_KEYS)


def _deposits_stop_at_fill(payload: dict[str, object], fill: _Fill) -> bool:
    first = _deposit_at_or_before(payload, "first_funded_at", "first_funded_block", fill)
    if not any(payload.get(key) is not None for key in _LAST_DEPOSIT_KEYS):
        return first is True
    last = _deposit_at_or_before(payload, "last_deposit_at", "last_funded_block", fill)
    return last is True and first is not False


def _deposit_at_or_before(
    payload: dict[str, object], clock_key: str, block_key: str, fill: _Fill
) -> bool | None:
    """Whether a deposit is at or before the fill; None when unprovable."""
    clock = _coerce_ts(payload.get(clock_key))
    block = _coerce_int(payload.get(block_key))
    if _after_fill(payload, block_key, fill):
        return False
    if clock is not None:
        return clock <= fill.trade_ts
    if block is None or fill.block_number is None:
        return None
    return True


def _empty_scan_covers(funding: ProxyFundingModel, payload: dict[str, object], fill: _Fill) -> bool:
    if funding.funding_lookup_status not in _EMPTY_SCAN_STATUSES:
        return False
    if funding_payload_scan_incomplete(payload):
        return False
    horizon = _coerce_ts(payload.get(SCAN_HORIZON_KEY))
    if horizon is None or horizon > fill.trade_ts:
        return False
    return _lookback_overlaps(payload, horizon, fill)


def _lookback_overlaps(payload: dict[str, object], horizon: datetime, fill: _Fill) -> bool:
    lookback = _coerce_int(payload.get("lookback_blocks")) or DEFAULT_MAX_LOOKBACK_BLOCKS
    covered_to = _coerce_int(payload.get("covered_to_block"))
    if covered_to is not None and fill.block_number is not None:
        return fill.block_number - covered_to < lookback
    return (fill.trade_ts - horizon).total_seconds() < lookback * _POLYGON_BLOCK_SECONDS


def _coerce_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _coerce_ts(value: object) -> datetime | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, datetime):
        return _as_utc(value)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(int(value), tz=UTC)
    if isinstance(value, str):
        return _parse_ts(value)
    return None


def _parse_ts(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _as_utc(parsed)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
