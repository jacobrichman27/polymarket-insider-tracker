"""Build combo-market metadata from public positions and activity rows."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object
from polymarket_insider_tracker.ingestor.archive.public_v2 import JsonRowsFetch


@dataclass(frozen=True)
class ComboMarketPayload:
    """Persistable combo metadata keyed by the stored tape condition id."""

    raw: dict[str, Any]
    outcomes: dict[str, Any]
    question: str | None
    leg_condition_ids: tuple[str, ...]


async def load_combo_market(
    *,
    condition_id: str,
    wallets: Sequence[tuple[str, str]],
    tape_tokens: Sequence[str],
    fetch_positions: JsonRowsFetch,
    fetch_activity: JsonRowsFetch,
) -> ComboMarketPayload | None:
    """Recover combo legs and Yes/No tokens from tape wallets."""
    outcomes: dict[str, Any] = {}
    legs: list[dict[str, Any]] = []
    raw_rows: list[dict[str, Any]] = []
    for wallet, _token_id in wallets:
        legs = await _accumulate_wallet_combo(
            wallet,
            condition_id,
            fetch_positions=fetch_positions,
            fetch_activity=fetch_activity,
            outcomes=outcomes,
            raw_rows=raw_rows,
            legs=legs,
        )
        if _tokens_mapped(outcomes, tape_tokens):
            break
    _complete_adjacent_combo_tokens(outcomes)
    if not legs or not outcomes:
        return None
    return ComboMarketPayload(
        raw=_combo_raw(condition_id, legs, raw_rows),
        outcomes=outcomes,
        question=_combo_question(legs),
        leg_condition_ids=_leg_condition_ids(legs),
    )


def truncated_token_payload(
    rows: Sequence[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Build Gamma-shaped metadata from ``/v2/tokens`` rows without rewriting tape ids."""
    outcomes = _outcomes_from_token_rows(rows)
    if not outcomes:
        return None
    first = rows[0]
    raw = {
        "question": _text(first.get("title")),
        "tokens": list(rows),
        "canonical_condition_id": _text(first.get("condition_id")),
        "outcomes": [outcomes[token]["outcome"] for token in outcomes],
    }
    return raw, outcomes


async def _accumulate_wallet_combo(
    wallet: str,
    condition_id: str,
    *,
    fetch_positions: JsonRowsFetch,
    fetch_activity: JsonRowsFetch,
    outcomes: dict[str, Any],
    raw_rows: list[dict[str, Any]],
    legs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    recovered = await _recover_wallet_combo(
        wallet,
        condition_id,
        fetch_positions=fetch_positions,
        fetch_activity=fetch_activity,
    )
    if recovered is None:
        return legs
    row, mapped = recovered
    raw_rows.append(row)
    _merge_outcomes(outcomes, mapped)
    if legs:
        return legs
    return _combo_legs(row)


async def _recover_wallet_combo(
    wallet: str,
    condition_id: str,
    *,
    fetch_positions: JsonRowsFetch,
    fetch_activity: JsonRowsFetch,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    positions = await fetch_positions(wallet, condition_id)
    mapped = _outcomes_from_position_rows(positions)
    if positions:
        return positions[0], mapped
    activity = await fetch_activity(wallet, condition_id)
    if not activity:
        return None
    return activity[0], {}


def _outcomes_from_position_rows(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    outcomes: dict[str, Any] = {}
    for row in rows:
        token = _text(row.get("combo_position_id"))
        label = _text(row.get("outcome_label"))
        index = _int_or_none(row.get("outcome_index"))
        if token is None or label is None or index is None:
            continue
        outcomes[token] = {"outcome": label, "outcome_index": index}
    return outcomes


def _outcomes_from_token_rows(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    outcomes: dict[str, Any] = {}
    for row in rows:
        token = _text(row.get("token_id"))
        label = _text(row.get("outcome"))
        index = _int_or_none(row.get("outcome_index"))
        if token is None or label is None or index is None:
            continue
        outcomes[token] = {"outcome": label, "outcome_index": index}
    return outcomes


def _combo_legs(row: dict[str, Any]) -> list[dict[str, Any]]:
    items = json_array(row.get("legs"))
    if items is None:
        return []
    legs: list[dict[str, Any]] = []
    for item in items:
        leg = json_object(item)
        if leg is not None:
            legs.append(leg)
    return legs


def _combo_question(legs: Sequence[dict[str, Any]]) -> str | None:
    titles = [piece for piece in (_leg_question_piece(leg) for leg in legs) if piece]
    if not titles:
        return None
    return " AND ".join(titles)


def _leg_question_piece(leg: dict[str, Any]) -> str | None:
    market = json_object(leg.get("market")) or {}
    title = _text(market.get("question")) or _text(market.get("title"))
    if title is None:
        return None
    chosen = _text(leg.get("leg_outcome_label"))
    if chosen is None:
        return title
    return f"{title} ({chosen})"


def _leg_condition_ids(legs: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    ids: list[str] = []
    for leg in legs:
        condition_id = _text(leg.get("leg_condition_id"))
        if condition_id is not None and condition_id not in ids:
            ids.append(condition_id)
    return tuple(ids)


def _combo_raw(
    condition_id: str,
    legs: Sequence[dict[str, Any]],
    rows: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "question": _combo_question(legs),
        "combo_condition_id": condition_id,
        "legs": list(legs),
        "source_rows": list(rows),
    }


def _complete_adjacent_combo_tokens(outcomes: dict[str, Any]) -> None:
    """Fill the paired combo token. Warehouse Yes/No ids are adjacent even/odd."""
    for token, mapped in list(outcomes.items()):
        _maybe_add_combo_sibling(outcomes, token, mapped)


def _maybe_add_combo_sibling(outcomes: dict[str, Any], token: str, mapped: object) -> None:
    sibling = _adjacent_combo_token(token)
    if sibling is None or sibling in outcomes:
        return
    paired = _paired_combo_outcome(mapped)
    if paired is not None:
        outcomes[sibling] = paired


def _adjacent_combo_token(token_id: str) -> str | None:
    if not token_id.isdigit():
        return None
    value = int(token_id)
    sibling = value + 1 if value % 2 == 0 else value - 1
    return str(sibling)


def _paired_combo_outcome(mapped: object) -> dict[str, Any] | None:
    row = json_object(mapped)
    if row is None:
        return None
    label = _text(row.get("outcome"))
    index = _int_or_none(row.get("outcome_index"))
    if label not in {"Yes", "No"} or index not in {0, 1}:
        return None
    sibling_index = 1 - index
    sibling_label = "No" if label == "Yes" else "Yes"
    return {"outcome": sibling_label, "outcome_index": sibling_index}


def _merge_outcomes(target: dict[str, Any], extra: dict[str, Any]) -> None:
    for token, mapped in extra.items():
        target.setdefault(token, mapped)


def _tokens_mapped(outcomes: dict[str, Any], tape_tokens: Sequence[str]) -> bool:
    if not tape_tokens:
        return bool(outcomes)
    return all(token in outcomes for token in tape_tokens)


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return _int_from_text(value)
    return None


def _int_from_text(value: str) -> int | None:
    text = value.strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None
