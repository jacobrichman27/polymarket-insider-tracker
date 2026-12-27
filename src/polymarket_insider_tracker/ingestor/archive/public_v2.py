"""Anonymous public v2 lookups for combo markets and truncated condition ids."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object
from polymarket_insider_tracker.redaction import redact_exception_message

logger = logging.getLogger(__name__)

DATA_API_V2_HOST = "https://data-api.polymarket.com/v2"
_USER_AGENT = "polymarket-insider-tracker-archive"

JsonRowsFetch = Callable[[str, str], Awaitable[list[dict[str, Any]]]]
TokenRowsFetch = Callable[[str], Awaitable[list[dict[str, Any]]]]


async def fetch_combo_positions(wallet: str, condition_id: str) -> list[dict[str, Any]]:
    """Open combo positions for one wallet and combo condition."""
    return await _fetch_v2_rows(
        "/positions/combos",
        {"user": wallet, "condition": condition_id, "limit": "5"},
    )


async def fetch_combo_activity(wallet: str, condition_id: str) -> list[dict[str, Any]]:
    """Combo activity rows for one wallet, including wallets that already exited."""
    return await _fetch_v2_rows(
        "/activity/combos",
        {"user": wallet, "condition": condition_id, "limit": "5"},
    )


async def fetch_condition_tokens(condition_id: str) -> list[dict[str, Any]]:
    """Canonical token rows for a 62- or 64-hex ordinary condition id."""
    return await _fetch_v2_rows("/tokens", {"condition": condition_id})


async def _fetch_v2_rows(path: str, params: dict[str, str]) -> list[dict[str, Any]]:
    body = await _fetch_v2_json(path, params)
    return _rows_from_body(body)


async def _fetch_v2_json(path: str, params: dict[str, str]) -> object | None:
    url = f"{DATA_API_V2_HOST}{path}"
    try:
        async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": _USER_AGENT}) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            payload: object = response.json()
            return payload
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.warning("public v2 fetch failed: %s", redact_exception_message(exc))
        return None


def _rows_from_body(body: object | None) -> list[dict[str, Any]]:
    mapping = json_object(body)
    raw_rows: object | None = mapping.get("data") if mapping is not None else body
    items = json_array(raw_rows)
    if items is None:
        return []
    rows: list[dict[str, Any]] = []
    for item in items:
        row = json_object(item)
        if row is not None:
            rows.append(row)
    return rows
