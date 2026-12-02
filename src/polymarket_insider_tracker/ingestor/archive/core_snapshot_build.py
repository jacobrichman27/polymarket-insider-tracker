"""Shared Core field materialization for enrichment and rematerialize."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.core_bias import combine_producer_results
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult
from polymarket_insider_tracker.ingestor.archive.core_v2_audit import end_date_from_raw_market
from polymarket_insider_tracker.ingestor.archive.market_context_core import (
    PRIOR_PRINTS_LIMIT,
    PRIOR_PRINTS_LOOKBACK,
    MarketContextCoreInputs,
    TapePricePrint,
    produce_market_context_core,
    stabilize_prior_prints,
)
from polymarket_insider_tracker.ingestor.archive.single_trade_core import (
    SingleTradeCoreInputs,
    match_once_notionals,
    produce_single_trade_core,
)
from polymarket_insider_tracker.storage.models import MarketVersionModel, TradeModel
from polymarket_insider_tracker.storage.repos import MarketsRepository

__all__ = ["build_core_producer_result"]


async def build_core_producer_result(session: AsyncSession, trade: TradeModel) -> ProducerResult:
    """Single-trade + market-context Core values at trade-time markets as-of."""
    market = await MarketsRepository(session).latest_at_or_before(
        trade.condition_id, trade.trade_ts
    )
    notionals_24h = await _market_fp_notionals(session, trade, hours=24)
    notionals_1h = await _market_fp_notionals(session, trade, hours=1)
    volume = sum(notionals_24h, start=Decimal(0)) if notionals_24h else None
    end_date = end_date_from_raw_market(None if market is None else market.raw_market_json)
    core = produce_single_trade_core(
        SingleTradeCoreInputs(
            price=trade.price,
            size_shares=trade.size_shares,
            notional_usdc=trade.notional_usdc,
            exposure_increases=str(trade.side or "").upper() == "BUY",
            trade_ts=trade.trade_ts,
            end_date=end_date,
            market_notionals_fp_once=notionals_24h,
            market_volume_fp_once=volume,
            wash_cleaned_denominator=False,
        )
    )
    market_context = await _market_context_result(
        session, trade, market=market, notionals_1h=notionals_1h, notionals_24h=notionals_24h
    )
    return combine_producer_results(core, market_context)


async def _market_context_result(
    session: AsyncSession,
    trade: TradeModel,
    *,
    market: MarketVersionModel | None,
    notionals_1h: list[Decimal],
    notionals_24h: list[Decimal],
) -> ProducerResult:
    prints, truncated = await _prior_price_prints(session, trade)
    return produce_market_context_core(
        MarketContextCoreInputs(
            trade_ts=trade.trade_ts,
            trade_price=trade.price,
            trade_token_id=str(trade.token_id),
            regime=None if market is None else market.info_knowability_regime,
            question=None if market is None else market.question,
            end_date_present=end_date_from_raw_market(
                None if market is None else market.raw_market_json
            )
            is not None,
            raw_market_json=None if market is None else market.raw_market_json,
            token_outcomes=None if market is None else market.token_outcomes,
            volume_notionals_1h_fp_once=notionals_1h,
            volume_notionals_24h_fp_once=notionals_24h,
            prior_prints_fp_once=prints,
            prior_prints_truncated=truncated,
        )
    )


async def _prior_price_prints(
    session: AsyncSession, trade: TradeModel
) -> tuple[list[TapePricePrint], bool]:
    window_start = trade.trade_ts - PRIOR_PRINTS_LOOKBACK
    result = await session.execute(
        select(
            TradeModel.trade_ts,
            TradeModel.token_id,
            TradeModel.price,
            TradeModel.fill_fingerprint,
            TradeModel.observation_id,
        )
        .where(TradeModel.condition_id == trade.condition_id)
        .where(TradeModel.trade_ts >= window_start)
        .where(TradeModel.trade_ts < trade.trade_ts)
        .where(TradeModel.fill_fingerprint.is_not(None))
        .order_by(
            TradeModel.trade_ts.desc(),
            TradeModel.fill_fingerprint.asc(),
            TradeModel.observation_id.asc(),
        )
        .limit(PRIOR_PRINTS_LIMIT)
    )
    rows: list[TapePricePrint] = []
    for trade_ts, token_id, price, fingerprint, observation_id in result.all():
        if fingerprint is None or price is None or token_id is None:
            continue
        rows.append(
            TapePricePrint(
                trade_ts=trade_ts,
                token_id=str(token_id),
                price=Decimal(price),
                fill_fingerprint=str(fingerprint),
                observation_id=str(observation_id),
            )
        )
    truncated = len(rows) >= PRIOR_PRINTS_LIMIT
    return stabilize_prior_prints(rows), truncated


async def _market_fp_notionals(
    session: AsyncSession, trade: TradeModel, *, hours: int
) -> list[Decimal]:
    window_start = trade.trade_ts - timedelta(hours=hours)
    result = await session.execute(
        select(TradeModel.fill_fingerprint, TradeModel.notional_usdc)
        .where(TradeModel.condition_id == trade.condition_id)
        .where(TradeModel.trade_ts >= window_start)
        .where(TradeModel.trade_ts < trade.trade_ts)
        .where(TradeModel.fill_fingerprint.is_not(None))
    )
    rows = [(str(fp), Decimal(n)) for fp, n in result.all() if fp is not None and n is not None]
    return match_once_notionals(rows)
