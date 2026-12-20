"""Trade-time market-context Core producers (knowability, deadline, tape)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, cast

from polymarket_insider_tracker.constants import (
    REGIME_NO_PRIVATE_EDGE,
    REGIME_PRIVATE_EDGE,
    REGIME_UNKNOWN,
)
from polymarket_insider_tracker.ingestor.archive.core_bias import (
    BIAS_PRIOR_PRINTS_LIMIT,
    BIAS_REGIME_UNMAPPED,
    BIAS_SIBLING_PRICES_MISSING,
    EXPLAINED_PRIOR_PRINT_ABSENT,
    EXPLAINED_VOLUME_WINDOW_EMPTY,
    FIELD_OK,
    core_status_from_fields,
)
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult
from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object
from polymarket_insider_tracker.ingestor.archive.markets import parse_token_outcome_prices

__all__ = [
    "PRIOR_PRINTS_LIMIT",
    "PRIOR_PRINTS_LOOKBACK",
    "PRIOR_PRINTS_ORDER_SQL",
    "MarketContextCoreInputs",
    "TapePricePrint",
    "blocked_price_before_lags",
    "could_outcome_be_knowable",
    "is_deadline_contract",
    "lag_blocked_by_prior_prints_limit",
    "match_once_price_prints",
    "outcome_rank_in_event",
    "price_before_at_lag",
    "produce_market_context_core",
    "proposal_pending",
    "stabilize_prior_prints",
    "yes_equivalent_price",
]

# Shared rematerialize/recompute contract: newest-first, then FP/obs tie-breaks.
PRIOR_PRINTS_ORDER_SQL = "trade_ts DESC, fill_fingerprint ASC, observation_id ASC"
PRIOR_PRINTS_LIMIT = 5000
# Must exceed the longest price_before lag (24h) so lag-equality does not
# make price_before_24h definitionally empty.
PRIOR_PRINTS_LOOKBACK = timedelta(hours=48)

_PRICE_LAGS: tuple[tuple[str, timedelta], ...] = (
    ("price_before_1m", timedelta(minutes=1)),
    ("price_before_1h", timedelta(hours=1)),
    ("price_before_24h", timedelta(hours=24)),
)


@dataclass(frozen=True)
class TapePricePrint:
    trade_ts: datetime
    token_id: str
    price: Decimal
    fill_fingerprint: str
    observation_id: str = ""


@dataclass(frozen=True)
class MarketContextCoreInputs:
    trade_ts: datetime
    trade_price: Decimal
    trade_token_id: str
    regime: str | None
    question: str | None
    end_date_present: bool
    raw_market_json: object | None
    token_outcomes: object | None
    volume_notionals_1h_fp_once: Sequence[Decimal]
    volume_notionals_24h_fp_once: Sequence[Decimal]
    prior_prints_fp_once: Sequence[TapePricePrint]
    prior_prints_truncated: bool = False


def produce_market_context_core(inputs: MarketContextCoreInputs) -> ProducerResult:
    """Materialize market-context Core fields; bias reasons explain non-ok nulls."""
    field_status: dict[str, str] = {}
    values: dict[str, Any] = {
        "could_outcome_be_knowable": _could_outcome(inputs.regime, field_status),
        "is_deadline_contract": is_deadline_contract(
            inputs.question, end_date_present=inputs.end_date_present
        ),
        "proposal_pending": proposal_pending(inputs.raw_market_json),
        "volume_1h_rebuilt": _sum_volume(inputs.volume_notionals_1h_fp_once),
        "volume_24h_rebuilt": _sum_volume(inputs.volume_notionals_24h_fp_once),
    }
    field_status["is_deadline_contract"] = FIELD_OK
    field_status["proposal_pending"] = FIELD_OK
    field_status["volume_1h_rebuilt"] = _volume_status(values["volume_1h_rebuilt"])
    field_status["volume_24h_rebuilt"] = _volume_status(values["volume_24h_rebuilt"])
    values["outcome_rank_in_event"] = _outcome_rank(inputs, field_status)
    before = _price_before_fields(inputs, field_status)
    values.update(before)
    values["price_drift_1h"] = _drift(inputs.trade_price, before["price_before_1h"])
    field_status["price_drift_1h"] = field_status["price_before_1h"]
    status = core_status_from_fields(field_status)
    return ProducerResult(status=status, values=values, field_status=field_status)


def lag_blocked_by_prior_prints_limit(
    *,
    truncated: bool,
    prints: Sequence[TapePricePrint],
    trade_ts: datetime,
    lag: timedelta,
) -> bool:
    """True when the row cap may hide the definitional last print at ``lag``."""
    if not truncated:
        return False
    cutoff = trade_ts - lag
    if not prints:
        return True
    oldest = min(row.trade_ts for row in prints)
    return oldest > cutoff


def blocked_price_before_lags(
    *,
    truncated: bool,
    prints: Sequence[TapePricePrint],
    trade_ts: datetime,
) -> tuple[timedelta, ...]:
    """Lags whose ``price_before_*`` would stamp ``prior_prints_limit`` under ``truncated``."""
    if not truncated:
        return ()
    return tuple(
        lag
        for _field_id, lag in _PRICE_LAGS
        if lag_blocked_by_prior_prints_limit(
            truncated=True, prints=prints, trade_ts=trade_ts, lag=lag
        )
    )


def could_outcome_be_knowable(regime: str | None) -> bool | None:
    """Map current knowability vocabulary only; unrecognized/legacy → null."""
    if regime is None or regime == REGIME_UNKNOWN:
        return None
    if regime == REGIME_PRIVATE_EDGE:
        return True
    if regime == REGIME_NO_PRIVATE_EDGE:
        return False
    return None


def is_deadline_contract(question: str | None, *, end_date_present: bool) -> bool:
    text = f" {question or ''} ".lower()
    cues = (" by ", " before ", " until ", " ahead of ")
    if any(cue in text for cue in cues):
        return True
    return end_date_present and "will " in text


def proposal_pending(raw_market_json: object | None) -> bool:
    mapping = json_object(raw_market_json)
    if mapping is None:
        return False
    singular = mapping.get("umaResolutionStatus")
    if isinstance(singular, str) and singular.lower() == "proposed":
        return True
    statuses = _parse_uma_statuses(mapping.get("umaResolutionStatuses"))
    return any(str(item).lower() == "proposed" for item in statuses)


def _parse_uma_statuses(raw: object) -> Sequence[object]:
    if isinstance(raw, str):
        return _decoded_uma_statuses(raw)
    items = json_array(raw)
    return () if items is None else items


def _decoded_uma_statuses(raw: str) -> Sequence[object]:
    try:
        decoded: object = json.loads(raw)
    except ValueError:
        return ()
    items = json_array(decoded)
    return () if items is None else items


def outcome_rank_in_event(trade_token_id: str, sibling_prices: Mapping[str, Decimal]) -> int | None:
    """1 = favourite (highest price); ties broken by token_id ascending."""
    if trade_token_id not in sibling_prices:
        return None
    ordered = sorted(sibling_prices.items(), key=lambda item: (-item[1], item[0]))
    for rank, (token_id, _price) in enumerate(ordered, start=1):
        if token_id == trade_token_id:
            return rank
    return None


def price_before_at_lag(inputs: MarketContextCoreInputs, *, lag: timedelta) -> Decimal | None:
    cutoff = inputs.trade_ts - lag
    for print_row in inputs.prior_prints_fp_once:
        if print_row.trade_ts > cutoff:
            continue
        equiv = yes_equivalent_price(
            print_row.price,
            source_token_id=print_row.token_id,
            target_token_id=inputs.trade_token_id,
            token_outcomes=inputs.token_outcomes,
        )
        if equiv is not None:
            return equiv.quantize(Decimal("0.000001"))
    return None


def yes_equivalent_price(
    price: Decimal,
    *,
    source_token_id: str,
    target_token_id: str,
    token_outcomes: object | None,
) -> Decimal | None:
    if source_token_id == target_token_id:
        return price
    if not _two_outcome_complement(token_outcomes, source_token_id, target_token_id):
        return None
    return Decimal(1) - price


def _two_outcome_complement(
    token_outcomes: object | None, source_token_id: str, target_token_id: str
) -> bool:
    labels = _outcome_labels(token_outcomes)
    if labels is None or len(labels) != 2:
        return False
    source = labels.get(source_token_id)
    target = labels.get(target_token_id)
    if source is None or target is None:
        return False
    return source != target


def _outcome_labels(token_outcomes: object | None) -> dict[str, str] | None:
    if not isinstance(token_outcomes, Mapping):
        return None
    mapping = cast(Mapping[object, object], token_outcomes)
    labels: dict[str, str] = {}
    for raw_token_id in mapping:
        token_id = str(raw_token_id)
        label = _outcome_label(mapping, token_id)
        if label is None:
            return None
        labels[token_id] = label.lower()
    return labels


def stabilize_prior_prints(rows: Sequence[TapePricePrint]) -> list[TapePricePrint]:
    """Apply PRIOR_PRINTS_ORDER_SQL semantics, then fingerprint match-once."""
    by_tie = sorted(rows, key=lambda row: (row.fill_fingerprint, row.observation_id))
    newest_first = sorted(by_tie, key=lambda row: row.trade_ts, reverse=True)
    return match_once_price_prints(newest_first)


def match_once_price_prints(rows: Sequence[TapePricePrint]) -> list[TapePricePrint]:
    """Keep the first print per fingerprint (rows must already be newest-first)."""
    seen: set[str] = set()
    out: list[TapePricePrint] = []
    for row in rows:
        if row.fill_fingerprint in seen:
            continue
        seen.add(row.fill_fingerprint)
        out.append(row)
    return out


def _outcome_rank(inputs: MarketContextCoreInputs, field_status: dict[str, str]) -> int | None:
    prices = parse_token_outcome_prices(inputs.raw_market_json)
    rank = outcome_rank_in_event(inputs.trade_token_id, prices)
    if rank is None:
        field_status["outcome_rank_in_event"] = BIAS_SIBLING_PRICES_MISSING
        return None
    field_status["outcome_rank_in_event"] = FIELD_OK
    return rank


def _could_outcome(regime: str | None, field_status: dict[str, str]) -> bool | None:
    value = could_outcome_be_knowable(regime)
    if value is None and regime not in (None, REGIME_UNKNOWN):
        field_status["could_outcome_be_knowable"] = BIAS_REGIME_UNMAPPED
        return None
    field_status["could_outcome_be_knowable"] = FIELD_OK
    return value


def _price_before_fields(
    inputs: MarketContextCoreInputs, field_status: dict[str, str]
) -> dict[str, Decimal | None]:
    out: dict[str, Decimal | None] = {}
    for field_id, lag in _PRICE_LAGS:
        out[field_id] = _price_before_field(inputs, field_id, lag, field_status)
    return out


def _price_before_field(
    inputs: MarketContextCoreInputs,
    field_id: str,
    lag: timedelta,
    field_status: dict[str, str],
) -> Decimal | None:
    blocked = lag_blocked_by_prior_prints_limit(
        truncated=inputs.prior_prints_truncated,
        prints=inputs.prior_prints_fp_once,
        trade_ts=inputs.trade_ts,
        lag=lag,
    )
    if blocked:
        field_status[field_id] = BIAS_PRIOR_PRINTS_LIMIT
        return None
    value = price_before_at_lag(inputs, lag=lag)
    if value is None:
        field_status[field_id] = EXPLAINED_PRIOR_PRINT_ABSENT
        return None
    field_status[field_id] = FIELD_OK
    return value


def _sum_volume(notionals: Sequence[Decimal]) -> Decimal | None:
    if not notionals:
        return None
    return sum(notionals, start=Decimal(0)).quantize(Decimal("0.000001"))


def _volume_status(value: object) -> str:
    return FIELD_OK if value is not None else EXPLAINED_VOLUME_WINDOW_EMPTY


def _drift(trade_price: Decimal, before: Decimal | None) -> Decimal | None:
    if before is None:
        return None
    return (trade_price - before).quantize(Decimal("0.000001"))


def _outcome_label(token_outcomes: object | None, token_id: str) -> str | None:
    mapping = json_object(token_outcomes)
    if mapping is None:
        return None
    entry = mapping.get(token_id)
    nested = json_object(entry)
    if nested is not None:
        label = nested.get("outcome")
        return str(label) if label is not None else None
    if entry is None:
        return None
    return str(entry)
