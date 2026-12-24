"""One hydrate/funding snapshot for Core and Useful on the same order-as-of contract."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.funding_sync import funding_payload_current
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    funding_payload_has_protocol_funder,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    ProxyFundingModel,
    TradeModel,
)

__all__ = [
    "FULLY_ENRICHED",
    "LIVE_AS_OF",
    "HydrateFundingSnapshot",
    "bound_funding_dim",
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
    """Latest wallet dim whose hydrate history stops at or before this fill."""
    result = await session.execute(
        select(ArchiveWalletModel)
        .where(ArchiveWalletModel.proxy_wallet == str(trade.proxy_wallet))
        .order_by(ArchiveWalletModel.known_at.desc())
    )
    for row in result.scalars():
        if wallet_covers_trade(row, trade):
            return row
    return None


async def funding_as_of_trade(session: AsyncSession, trade: TradeModel) -> ProxyFundingModel | None:
    """Latest funding dim whose deposits stop at or before this fill."""
    result = await session.execute(
        select(ProxyFundingModel)
        .where(ProxyFundingModel.proxy_wallet == str(trade.proxy_wallet))
        .order_by(ProxyFundingModel.known_at.desc())
    )
    for row in result.scalars():
        if funding_covers_trade(row, trade):
            return row
    return None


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
    """True when this wallet dim does not include activity after the fill."""
    trade_ts = _as_utc(trade.trade_ts)
    if wallet.event_horizon_at is not None:
        return _as_utc(wallet.event_horizon_at) <= trade_ts
    last_trade = _payload_ts(wallet.payload, "last_trade_ts")
    if last_trade is not None:
        return last_trade < trade_ts
    return True


def funding_covers_trade(funding: ProxyFundingModel, trade: TradeModel) -> bool:
    """True when this funding dim does not include deposits after the fill."""
    return funding_covers_fill(funding, trade_ts=trade.trade_ts, block_number=trade.block_number)


def funding_covers_fill(
    funding: ProxyFundingModel,
    *,
    trade_ts: datetime,
    block_number: int | None,
) -> bool:
    """True when this funding dim does not include deposits after the fill."""
    if _block_after_fill(funding, block_number):
        return False
    last_deposit = _payload_ts(funding.payload, "last_deposit_at")
    if last_deposit is not None:
        return last_deposit <= _as_utc(trade_ts)
    first_funded = _payload_ts(funding.payload, "first_funded_at")
    if first_funded is not None:
        return first_funded <= _as_utc(trade_ts)
    return True


def _block_after_fill(funding: ProxyFundingModel, block_number: int | None) -> bool:
    last_block = _payload_int(funding.payload, "last_funded_block")
    if last_block is None or block_number is None:
        return False
    return last_block > int(block_number)


def _payload_ts(payload: object | None, key: str) -> datetime | None:
    mapping = json_object(payload)
    if mapping is None:
        return None
    return _coerce_ts(mapping.get(key))


def _payload_int(payload: object | None, key: str) -> int | None:
    mapping = json_object(payload)
    if mapping is None:
        return None
    return _coerce_int(mapping.get(key))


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
