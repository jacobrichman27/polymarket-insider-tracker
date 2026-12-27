"""Shared enrichment-arm reuse by grain + tape pair-assist for counterparties."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import datetime
from typing import NamedTuple, cast

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.funding_sync import (
    funding_dim_blocks_reuse,
    funding_payload_current,
)
from polymarket_insider_tracker.ingestor.archive.hydrate_funding_snapshot import (
    funding_as_of_trade,
    wallet_as_of_trade,
)
from polymarket_insider_tracker.ingestor.archive.receipt_decode import V2_EXCHANGE_TAKERS
from polymarket_insider_tracker.ingestor.archive.wallet_hydrate import (
    hydrate_dim_blocks_reuse,
    hydrate_payload_current,
)
from polymarket_insider_tracker.storage.models import TradeModel

__all__ = ["apply_tape_pair_assist", "load_shared_arm_reuse", "lock_same_tx_trades"]

# Do not reuse ``pending``: stub pending must be upgradeable when real runners land.
_FUNDING_REUSE = frozenset({"ok", "partial", "miss", "hit", "failed", "skipped_budget"})
_HYDRATE_REUSE = frozenset({"ok", "partial", "miss", "hit", "failed", "skipped_budget"})
_RECEIPT_KEEPS_COUNTERPARTIES = frozenset({"ok", "partial"})


async def load_shared_arm_reuse(session: AsyncSession, trade: TradeModel) -> dict[str, str]:
    """Reuse funding/hydrate by proxy. Receipt is not status-reused across legs.

    FR-017 still spends receipt RPC once per tx via ``CachingReceiptFetcher``; each
    observation decodes its own wallet/token fields from the cached receipt.

    Funding reuses the **latest dim status** (S-030), not a sibling trade stamp.
    Hydrate still reuses a sibling trade status when the latest dim allows it.
    """
    reuse: dict[str, str] = {}
    await _maybe_reuse_funding_from_dim(session, trade, reuse)
    await _maybe_reuse_arm(
        session,
        trade,
        reuse=reuse,
        arm="hydrate",
        allowed=_HYDRATE_REUSE,
        column="wallet_hydrate_status",
        allowed_dim=_hydrate_reuse_allowed,
    )
    return reuse


async def _maybe_reuse_funding_from_dim(
    session: AsyncSession, trade: TradeModel, reuse: dict[str, str]
) -> None:
    """Stamp funding from the latest reusable proxy_funding row (authoritative)."""
    row = await funding_as_of_trade(session, trade)
    if row is None or not funding_payload_current(row.payload):
        return
    if funding_dim_blocks_reuse(row, can_upgrade=True):
        return
    if row.funding_lookup_status in _FUNDING_REUSE:
        reuse["funding"] = row.funding_lookup_status


async def _maybe_reuse_arm(
    session: AsyncSession,
    trade: TradeModel,
    *,
    reuse: dict[str, str],
    arm: str,
    allowed: frozenset[str],
    column: str,
    allowed_dim: Callable[[AsyncSession, TradeModel], Awaitable[bool]],
) -> None:
    if not await allowed_dim(session, trade):
        return
    status = await _sibling_status(session, trade, column=column, allowed=allowed)
    if status is not None:
        reuse[arm] = status


async def _hydrate_reuse_allowed(session: AsyncSession, trade: TradeModel) -> bool:
    row = await wallet_as_of_trade(session, trade)
    if row is None or not hydrate_payload_current(row.payload):
        return False
    return not hydrate_dim_blocks_reuse(row, can_upgrade=True)


def _wallet_id(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().lower()


def _unique_wallets(wallets: Iterable[object]) -> list[str]:
    chosen: dict[str, str] = {}
    for wallet in wallets:
        key = _wallet_id(wallet)
        if not key or key in V2_EXCHANGE_TAKERS or key in chosen:
            continue
        chosen[key] = key
    return [chosen[key] for key in sorted(chosen)]


class _TapeLeg(NamedTuple):
    observation_id: str
    trade_ts: datetime
    proxy_wallet: str
    condition_id: str
    token_id: str
    side: str
    receipt_status: str
    counterparty_wallets: object


def _leg_from_trade(trade: TradeModel) -> _TapeLeg:
    return _TapeLeg(
        observation_id=trade.observation_id,
        trade_ts=trade.trade_ts,
        proxy_wallet=trade.proxy_wallet,
        condition_id=trade.condition_id,
        token_id=trade.token_id,
        side=trade.side,
        receipt_status=trade.receipt_status,
        counterparty_wallets=trade.counterparty_wallets,
    )


def _same_market_other_wallet(trade: _TapeLeg, sibling: _TapeLeg) -> bool:
    if sibling.observation_id == trade.observation_id:
        return False
    if sibling.condition_id != trade.condition_id:
        return False
    sibling_wallet = _wallet_id(sibling.proxy_wallet)
    if not sibling_wallet or sibling_wallet == _wallet_id(trade.proxy_wallet):
        return False
    return sibling_wallet not in V2_EXCHANGE_TAKERS


def fill_counterparty_leg(trade: _TapeLeg, sibling: _TapeLeg) -> bool:
    """True when sibling is the other side of this fill on the same market."""
    if not _same_market_other_wallet(trade, sibling):
        return False
    if sibling.token_id == trade.token_id:
        return sibling.side != trade.side
    return sibling.side == trade.side


def _stored_counterparties(leg: _TapeLeg) -> list[str]:
    raw = leg.counterparty_wallets
    if not isinstance(raw, list):
        return []
    return _unique_wallets(cast(Sequence[object], raw))


def _receipt_counterparties(leg: _TapeLeg) -> list[str]:
    if leg.receipt_status not in _RECEIPT_KEEPS_COUNTERPARTIES:
        return []
    return _stored_counterparties(leg)


def _tape_counterparties(trade: _TapeLeg, legs: Sequence[_TapeLeg]) -> list[str]:
    wallets = [leg.proxy_wallet for leg in legs if fill_counterparty_leg(trade, leg)]
    return _unique_wallets(wallets)


def _merged_counterparties(trade: _TapeLeg, legs: Sequence[_TapeLeg]) -> list[str]:
    return _unique_wallets([*_receipt_counterparties(trade), *_tape_counterparties(trade, legs)])


def _assign_counterparties(trade: TradeModel, wallets: list[str]) -> None:
    trade.counterparty_wallets = wallets or None


async def _same_tx_legs(session: AsyncSession, trade: TradeModel) -> list[_TapeLeg]:
    result = await session.execute(
        select(
            TradeModel.observation_id,
            TradeModel.trade_ts,
            TradeModel.proxy_wallet,
            TradeModel.condition_id,
            TradeModel.token_id,
            TradeModel.side,
            TradeModel.receipt_status,
            TradeModel.counterparty_wallets,
        ).where(TradeModel.transaction_hash == trade.transaction_hash)
    )
    return [_TapeLeg(*row) for row in result.all()]


async def _write_opposite_leg_edges(
    session: AsyncSession,
    trade: TradeModel,
    legs: Sequence[_TapeLeg],
) -> None:
    featured = _leg_from_trade(trade)
    for sibling in legs:
        if not fill_counterparty_leg(featured, sibling):
            continue
        wallets = _merged_counterparties(sibling, legs)
        await session.execute(
            update(TradeModel)
            .where(TradeModel.observation_id == sibling.observation_id)
            .where(TradeModel.trade_ts == sibling.trade_ts)
            .values(counterparty_wallets=wallets or None)
        )


async def apply_tape_pair_assist(session: AsyncSession, trade: TradeModel) -> list[str]:
    """Keep fill counterparties; tape assist may add opposite or complementary legs."""
    # Same-tx locks belong here, not at enrich start: pair-assist is the write
    # that mutates sibling counterparty lists.
    await lock_same_tx_trades(session, trade.transaction_hash)
    legs = await _same_tx_legs(session, trade)
    merged = _merged_counterparties(_leg_from_trade(trade), legs)
    _assign_counterparties(trade, merged)
    await _write_opposite_leg_edges(session, trade, legs)
    await session.flush()
    return merged


async def lock_same_tx_trades(session: AsyncSession, transaction_hash: str) -> None:
    """Lock same-tx fills one row at a time in ``(trade_ts, observation_id)`` order.

    PostgreSQL does not acquire ``FOR UPDATE`` locks in ``ORDER BY`` order, so a
    single multi-row lock still deadlocks when two workers write sibling
    counterparties. Claim already admits at most one running enrichment per
    transaction; this lock covers the pair-assist write itself.
    """
    rows = await _same_tx_lock_keys(session, transaction_hash)
    if session.get_bind().dialect.name != "postgresql":
        return
    for trade_ts, observation_id in rows:
        await _lock_one_trade(session, trade_ts, observation_id)


async def _same_tx_lock_keys(
    session: AsyncSession, transaction_hash: str
) -> list[tuple[datetime, str]]:
    result = await session.execute(
        select(TradeModel.trade_ts, TradeModel.observation_id)
        .where(TradeModel.transaction_hash == transaction_hash)
        .order_by(TradeModel.trade_ts.asc(), TradeModel.observation_id.asc())
    )
    return [(trade_ts, str(observation_id)) for trade_ts, observation_id in result.all()]


async def _lock_one_trade(session: AsyncSession, trade_ts: datetime, observation_id: str) -> None:
    await session.execute(
        select(TradeModel.observation_id)
        .where(TradeModel.trade_ts == trade_ts)
        .where(TradeModel.observation_id == observation_id)
        .with_for_update()
    )


async def _sibling_status(
    session: AsyncSession,
    trade: TradeModel,
    *,
    column: str,
    allowed: frozenset[str],
) -> str | None:
    col = getattr(TradeModel, column)
    result = await session.execute(
        select(col)
        .where(TradeModel.proxy_wallet == trade.proxy_wallet)
        .where(TradeModel.observation_id != trade.observation_id)
        .where(col.in_(allowed))
        .limit(1)
    )
    return result.scalar_one_or_none()
