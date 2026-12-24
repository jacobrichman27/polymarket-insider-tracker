"""Dune SQL execute / poll / page client for bulk identity sync."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import httpx

from polymarket_insider_tracker.ingestor.archive.dune_lookup_row import DUNE_TABLE
from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object

__all__ = [
    "DUNE_API_BASE",
    "DuneSqlClient",
    "DuneSqlError",
    "lookup_sql_for_wallets",
]

DUNE_API_BASE = "https://api.dune.com/api/v1"
_PAGE_LIMIT = 1000
_POLL_ATTEMPTS = 30
_POLL_SECONDS = 1.0
_TERMINAL = frozenset({"QUERY_STATE_COMPLETED", "QUERY_STATE_FAILED", "QUERY_STATE_CANCELLED"})


class DuneSqlError(RuntimeError):
    """Dune SQL execution or result fetch failed."""


@dataclass(frozen=True)
class DuneSqlPage:
    rows: tuple[dict[str, object], ...]
    next_offset: int | None
    credits_used: str | None


class DuneSqlClient:
    """Execute SQL on Dune and page the completed result."""

    def __init__(
        self,
        *,
        api_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
        poll_seconds: float = _POLL_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._transport = transport
        self._timeout = timeout
        self._poll_seconds = poll_seconds

    async def fetch_lookup_rows(
        self, wallets: Sequence[str]
    ) -> tuple[list[dict[str, object]], str | None]:
        """Return lookup rows for the given proxy wallets."""
        if not wallets:
            return [], None
        execution_id = await self._execute(lookup_sql_for_wallets(wallets))
        credits = await self._wait(execution_id)
        rows = await self._all_rows(execution_id)
        return rows, credits

    async def _execute(self, sql: str) -> str:
        body = await self._post("/sql/execute", {"sql": sql, "performance": "medium"})
        execution_id = body.get("execution_id")
        if not isinstance(execution_id, str) or not execution_id:
            raise DuneSqlError("Dune execute response missing execution_id")
        return execution_id

    async def _wait(self, execution_id: str) -> str | None:
        for _ in range(_POLL_ATTEMPTS):
            body = await self._get(f"/execution/{execution_id}/status")
            state = body.get("state")
            if state == "QUERY_STATE_COMPLETED":
                return _credits(body)
            if state in _TERMINAL:
                raise DuneSqlError(f"Dune execution ended in {state}")
            await asyncio.sleep(self._poll_seconds)
        raise DuneSqlError("Dune execution did not finish")

    async def _all_rows(self, execution_id: str) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        offset = 0
        while True:
            page = await self._page(execution_id, offset)
            rows.extend(page.rows)
            if page.next_offset is None:
                return rows
            offset = page.next_offset

    async def _page(self, execution_id: str, offset: int) -> DuneSqlPage:
        path = f"/execution/{execution_id}/results?limit={_PAGE_LIMIT}&offset={offset}"
        body = await self._get(path)
        rows = _result_rows(body.get("result"))
        next_offset = body.get("next_offset")
        nxt = next_offset if isinstance(next_offset, int) else None
        return DuneSqlPage(rows=rows, next_offset=nxt, credits_used=_credits(body))

    async def _post(self, path: str, payload: Mapping[str, str]) -> dict[str, object]:
        return await self._request("POST", path, payload)

    async def _get(self, path: str) -> dict[str, object]:
        return await self._request("GET", path, None)

    async def _request(
        self, method: str, path: str, payload: Mapping[str, str] | None
    ) -> dict[str, object]:
        headers = {"X-Dune-Api-Key": self._api_key, "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout
            ) as client:
                response = await client.request(
                    method, DUNE_API_BASE + path, headers=headers, json=payload
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DuneSqlError("Dune request failed") from exc
        mapping = json_object(body)
        if mapping is None:
            raise DuneSqlError("Dune response was not an object")
        return mapping


def _result_rows(raw: object) -> tuple[dict[str, object], ...]:
    mapping = json_object(raw)
    if mapping is None:
        return ()
    items = json_array(mapping.get("rows")) or []
    rows: list[dict[str, object]] = []
    for item in items:
        row = json_object(item)
        if row is not None:
            rows.append(row)
    return tuple(rows)


def lookup_sql_for_wallets(wallets: Sequence[str]) -> str:
    """Build a bounded IN-list query. Wallets must already be 0x-hex addresses."""
    listed = ", ".join(_varbinary_literal(wallet) for wallet in wallets)
    return (
        "SELECT created_time, wallet_type, "
        "CAST(owner AS VARCHAR) AS owner, "
        "CAST(polymarket_wallet AS VARCHAR) AS polymarket_wallet, "
        "first_funded_time, "
        "CAST(first_funded_by AS VARCHAR) AS first_funded_by, "
        "CAST(first_funded_tx_hash AS VARCHAR) AS first_funded_tx_hash, "
        "has_been_funded "
        f"FROM {DUNE_TABLE} "
        f"WHERE polymarket_wallet IN ({listed})"
    )


def _varbinary_literal(wallet: str) -> str:
    text = wallet.strip().lower()
    if not text.startswith("0x") or len(text) != 42:
        raise DuneSqlError("Dune wallet filter is not a 20-byte hex address")
    body = text[2:]
    if any(ch not in "0123456789abcdef" for ch in body):
        raise DuneSqlError("Dune wallet filter is not a 20-byte hex address")
    return text


def _credits(body: Mapping[str, object]) -> str | None:
    raw = body.get("execution_cost_credits")
    if raw is None:
        return None
    return str(raw)
