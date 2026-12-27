"""Append-on-change versioned markets writer and snapshot join."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.storage.repos import MarketsRepository


@dataclass(frozen=True)
class MarketSnapshot:
    condition_id: str
    known_at: datetime
    token_outcomes: dict[str, Any]
    question: str | None = None
    series_slug: str | None = None
    info_knowability_regime: str | None = None
    knowable_from: datetime | None = None
    knowability_label_source: str | None = None
    knowability_policy_version: str | None = None
    knowability_confidence: float | None = None
    knowability_model_version: str | None = None
    source_version: str | None = None


@dataclass(frozen=True)
class _MarketAttrs:
    token_outcomes: tuple[tuple[str, str], ...]
    question: str | None
    series_slug: str | None
    info_knowability_regime: str | None
    knowable_from: datetime | None
    knowability_label_source: str | None
    knowability_policy_version: str | None
    knowability_confidence: float | None
    knowability_model_version: str | None
    source_version: str | None


def _as_dict(value: object) -> dict[str, Any]:
    if isinstance(value, dict):
        return cast(dict[str, Any], value)
    return {}


def _outcomes_from_row(value: object) -> dict[str, Any]:
    return _as_dict(value)


async def snapshot_at(
    session: AsyncSession,
    *,
    condition_id: str,
    at: datetime,
    policy_version: str | None = None,
) -> MarketSnapshot | None:
    """As-of markets join.

    Omit ``policy_version`` for token/Gamma metadata (any stamp). Pass the current
    knowability policy when the caller will use regime labels.
    """
    repo = MarketsRepository(session)
    row = await repo.latest_at_or_before(condition_id, at, policy_version=policy_version)
    if row is None:
        return None
    return MarketSnapshot(
        condition_id=row.condition_id,
        known_at=row.known_at,
        token_outcomes=_outcomes_from_row(row.token_outcomes),
        question=row.question,
        series_slug=row.series_slug,
        info_knowability_regime=row.info_knowability_regime,
        knowable_from=row.knowable_from,
        knowability_label_source=row.knowability_label_source,
        knowability_policy_version=row.knowability_policy_version,
        knowability_confidence=_confidence_float(row.knowability_confidence),
        knowability_model_version=row.knowability_model_version,
        source_version=row.source_version,
    )


async def earliest_repair_map(
    session: AsyncSession,
    *,
    condition_id: str,
    token_id: str,
) -> dict[str, Any] | None:
    """Earliest token map for repair. ``None`` means no markets row yet."""
    rows = await MarketsRepository(session).versions_oldest_first(condition_id)
    if not rows:
        return None
    for row in rows:
        outcomes = _outcomes_from_row(row.token_outcomes)
        if token_id in outcomes:
            return outcomes
    return {}


def _confidence_float(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _freeze_outcomes(outcomes: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    for key in sorted(outcomes):
        items.append((key, repr(outcomes[key])))
    return tuple(items)


def _attrs(
    *,
    token_outcomes: dict[str, Any],
    question: str | None,
    series_slug: str | None,
    info_knowability_regime: str | None,
    knowable_from: datetime | None,
    knowability_label_source: str | None,
    knowability_policy_version: str | None,
    knowability_confidence: float | None,
    knowability_model_version: str | None,
    source_version: str | None,
) -> _MarketAttrs:
    return _MarketAttrs(
        token_outcomes=_freeze_outcomes(token_outcomes),
        question=question,
        series_slug=series_slug,
        info_knowability_regime=info_knowability_regime,
        knowable_from=knowable_from,
        knowability_label_source=knowability_label_source,
        knowability_policy_version=knowability_policy_version,
        knowability_confidence=knowability_confidence,
        knowability_model_version=knowability_model_version,
        source_version=source_version,
    )


def attributes_changed(
    existing: MarketSnapshot,
    *,
    token_outcomes: dict[str, Any],
    question: str | None,
    series_slug: str | None,
    info_knowability_regime: str | None,
    knowable_from: datetime | None,
    knowability_label_source: str | None,
    knowability_policy_version: str | None,
    knowability_confidence: float | None,
    knowability_model_version: str | None,
    source_version: str | None,
) -> bool:
    left = _attrs(
        token_outcomes=existing.token_outcomes,
        question=existing.question,
        series_slug=existing.series_slug,
        info_knowability_regime=existing.info_knowability_regime,
        knowable_from=existing.knowable_from,
        knowability_label_source=existing.knowability_label_source,
        knowability_policy_version=existing.knowability_policy_version,
        knowability_confidence=existing.knowability_confidence,
        knowability_model_version=existing.knowability_model_version,
        source_version=existing.source_version,
    )
    right = _attrs(
        token_outcomes=token_outcomes,
        question=question,
        series_slug=series_slug,
        info_knowability_regime=info_knowability_regime,
        knowable_from=knowable_from,
        knowability_label_source=knowability_label_source,
        knowability_policy_version=knowability_policy_version,
        knowability_confidence=knowability_confidence,
        knowability_model_version=knowability_model_version,
        source_version=source_version,
    )
    return left != right


async def append_market_version(
    session: AsyncSession,
    *,
    condition_id: str,
    token_outcomes: dict[str, Any],
    known_at: datetime | None = None,
    question: str | None = None,
    series_slug: str | None = None,
    info_knowability_regime: str | None = None,
    knowable_from: datetime | None = None,
    knowability_label_source: str | None = None,
    knowability_policy_version: str | None = None,
    knowability_confidence: float | None = None,
    knowability_model_version: str | None = None,
    source_version: str | None = None,
    raw_market_json: object | None = None,
) -> MarketSnapshot | None:
    """Append a markets row only when attributes change. Returns new/latest snapshot."""
    stamp = known_at if known_at is not None else datetime.now(UTC)
    repo = MarketsRepository(session)
    latest = await repo.latest(condition_id)
    if latest is not None:
        current = MarketSnapshot(
            condition_id=latest.condition_id,
            known_at=latest.known_at,
            token_outcomes=_outcomes_from_row(latest.token_outcomes),
            question=latest.question,
            series_slug=latest.series_slug,
            info_knowability_regime=latest.info_knowability_regime,
            knowable_from=latest.knowable_from,
            knowability_label_source=latest.knowability_label_source,
            knowability_policy_version=latest.knowability_policy_version,
            knowability_confidence=_confidence_float(latest.knowability_confidence),
            knowability_model_version=latest.knowability_model_version,
            source_version=latest.source_version,
        )
        changed = attributes_changed(
            current,
            token_outcomes=token_outcomes,
            question=question,
            series_slug=series_slug,
            info_knowability_regime=info_knowability_regime,
            knowable_from=knowable_from,
            knowability_label_source=knowability_label_source,
            knowability_policy_version=knowability_policy_version,
            knowability_confidence=knowability_confidence,
            knowability_model_version=knowability_model_version,
            source_version=source_version,
        )
        if not changed:
            return current
    row = await repo.append_version(
        condition_id=condition_id,
        known_at=stamp,
        token_outcomes=token_outcomes,
        question=question,
        series_slug=series_slug,
        info_knowability_regime=info_knowability_regime,
        knowable_from=knowable_from,
        knowability_label_source=knowability_label_source,
        knowability_policy_version=knowability_policy_version,
        knowability_confidence=knowability_confidence,
        knowability_model_version=knowability_model_version,
        source_version=source_version,
        raw_market_json=raw_market_json,
    )
    return MarketSnapshot(
        condition_id=row.condition_id,
        known_at=row.known_at,
        token_outcomes=_outcomes_from_row(row.token_outcomes),
        question=row.question,
        series_slug=row.series_slug,
        info_knowability_regime=row.info_knowability_regime,
        knowable_from=row.knowable_from,
        knowability_label_source=row.knowability_label_source,
        knowability_policy_version=row.knowability_policy_version,
        knowability_confidence=_confidence_float(row.knowability_confidence),
        knowability_model_version=row.knowability_model_version,
        source_version=row.source_version,
    )


def parse_token_outcomes(raw: object) -> dict[str, Any]:
    """Build token_id → {outcome, outcome_index} from Gamma market JSON.

    Documented Gamma ``GET /markets`` shape: ``outcomes`` and ``clobTokenIds``
    are JSON-encoded strings, index-aligned. Protocol v2 may leave
    ``clobTokenIds`` null and expose ``positionIds`` as a native string array.
    """
    body = _as_dict(raw)
    if not body:
        return {}
    # Live Gamma encodes outcomes as a JSON string (not a native list).
    labels = _json_encoded_list(body.get("outcomes"))
    token_ids = _token_id_list(body)
    if not token_ids or not labels:
        return {}
    return _zip_token_outcomes(token_ids, labels)


def parse_token_outcome_prices(raw: object) -> dict[str, Decimal]:
    """Build token_id → outcome price from Gamma ``outcomePrices`` (index-aligned)."""
    body = _as_dict(raw)
    if not body:
        return {}
    token_ids = _token_id_list(body)
    prices = _flexible_list(body.get("outcomePrices"))
    if not token_ids or not prices:
        return {}
    return _zip_token_prices(token_ids, prices)


def _zip_token_prices(token_ids: list[object], prices: list[object]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for index, token_id in enumerate(token_ids):
        price = _price_at(prices, index)
        if price is None:
            continue
        out[str(token_id)] = price
    return out


def _price_at(prices: list[object], index: int) -> Decimal | None:
    if index >= len(prices):
        return None
    return _as_decimal(prices[index])


def _token_id_list(body: dict[str, Any]) -> list[object]:
    token_ids = _flexible_list(body.get("clobTokenIds"))
    if token_ids:
        return token_ids
    return _flexible_list(body.get("positionIds"))


def _flexible_list(raw: object) -> list[object]:
    encoded = _json_encoded_list(raw)
    if encoded:
        return encoded
    if isinstance(raw, list):
        return cast(list[object], raw)
    return []


def _json_encoded_list(raw: object) -> list[object]:
    if not isinstance(raw, str):
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if isinstance(parsed, list):
        return cast(list[object], parsed)
    return []


def _as_decimal(raw: object) -> Decimal | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _zip_token_outcomes(token_ids: list[object], labels: list[object]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for index, token_id in enumerate(token_ids):
        label: object | None = labels[index] if index < len(labels) else None
        out[str(token_id)] = {"outcome": label, "outcome_index": index}
    return out
