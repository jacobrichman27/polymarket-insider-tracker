"""Bulk Dune identity and curated exact first-funding sync."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from polymarket_insider_tracker.ingestor.archive.dune_exact_funding import (
    preserve_curated_first_fund,
)
from polymarket_insider_tracker.ingestor.archive.dune_identity_sync import sync_dune_identity
from polymarket_insider_tracker.ingestor.archive.dune_lookup_row import parse_dune_lookup_row
from polymarket_insider_tracker.ingestor.archive.dune_sql_client import (
    DuneSqlClient,
    lookup_sql_for_wallets,
)
from polymarket_insider_tracker.ingestor.archive.funding_sync import FundingLookupResult
from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    POLYMARKET_PROTOCOL_CONTRACTS,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import DuneIdentitySyncRunModel, ProxyFundingModel
from tests.ingestor.featured_enrichment_harness import memory_factory, stamp, trade_row

_PROXY = "0x1111111111111111111111111111111111111111"
_OWNER = "0x2222222222222222222222222222222222222222"
_FUNDER = "0x3333333333333333333333333333333333333333"
_PROTOCOL = next(iter(POLYMARKET_PROTOCOL_CONTRACTS))


class _FakeDuneClient:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows
        self.batches: list[list[str]] = []

    async def fetch_lookup_rows(
        self, wallets: Sequence[str]
    ) -> tuple[list[dict[str, object]], str | None]:
        self.batches.append(list(wallets))
        wanted = set(wallets)
        matched = [
            row for row in self.rows if str(row.get("polymarket_wallet", "")).lower() in wanted
        ]
        return matched, "1.5"


def _lookup_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "polymarket_wallet": _PROXY,
        "owner": _OWNER,
        "wallet_type": "safe",
        "created_time": "2026-11-01T00:00:00Z",
        "first_funded_time": "2026-11-02T00:00:00Z",
        "first_funded_by": _FUNDER,
        "first_funded_tx_hash": "0x" + "ab" * 32,
        "has_been_funded": True,
    }
    row.update(overrides)
    return row


def test_parse_dune_lookup_row_normalizes_hex_without_prefix() -> None:
    parsed = parse_dune_lookup_row(
        _lookup_row(polymarket_wallet=_PROXY[2:], owner=_OWNER[2:], first_funded_by=_FUNDER[2:])
    )
    assert parsed is not None
    assert parsed.proxy_wallet == _PROXY
    assert parsed.owner_address == _OWNER
    assert parsed.first_funder == _FUNDER


def test_parse_dune_lookup_row_excludes_protocol_first_funder() -> None:
    parsed = parse_dune_lookup_row(_lookup_row(first_funded_by=_PROTOCOL))
    assert parsed is not None
    assert parsed.first_funder is None
    assert parsed.protocol_first_funder == _PROTOCOL


def test_lookup_sql_uses_v2_table_and_hex_literals() -> None:
    sql = lookup_sql_for_wallets([_PROXY])
    assert "polymarket_polygon.users_address_lookup_v2" in sql
    assert _PROXY in sql
    assert "users_address_lookup " not in sql


@pytest.mark.asyncio
async def test_dune_sql_client_pages_fake_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sql/execute"):
            return httpx.Response(200, json={"execution_id": "exec-1"})
        if request.url.path.endswith("/status"):
            return httpx.Response(
                200, json={"state": "QUERY_STATE_COMPLETED", "execution_cost_credits": 2}
            )
        return httpx.Response(
            200,
            json={"result": {"rows": [_lookup_row()]}, "next_offset": None},
        )

    client = DuneSqlClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        poll_seconds=0,
    )
    rows, credits = await client.fetch_lookup_rows([_PROXY])
    assert credits == "2"
    assert rows[0]["polymarket_wallet"] == _PROXY


@pytest.mark.asyncio
async def test_sync_writes_identity_and_curated_exact_first_fund() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(trade_row(observation_id="obs-dune", trade_ts=ts, wallet=_PROXY))
        await session.flush()
        result = await sync_dune_identity(session, _FakeDuneClient([_lookup_row()]))
        await session.commit()
        funding = (
            await session.execute(
                select(ProxyFundingModel).where(ProxyFundingModel.proxy_wallet == _PROXY)
            )
        ).scalar_one()
        run = (await session.execute(select(DuneIdentitySyncRunModel))).scalar_one()
    await engine.dispose()
    assert result.rows_written == 1
    assert funding.owner_address == _OWNER
    assert funding.wallet_type == "safe"
    assert funding.first_funding_exact is True
    assert funding.funding_source == "dune"
    assert funding.funding_lookup_status == "hit"
    payload = json_object(funding.payload)
    assert payload is not None
    assert payload["first_funder"] == _FUNDER
    assert payload["exactness_reason"] == "dune_curated_first_fund"
    assert run.status == "ok"
    assert run.rows_written == 1


@pytest.mark.asyncio
async def test_sync_overlays_identity_without_claiming_transfer_hit() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(trade_row(observation_id="obs-overlay", trade_ts=ts, wallet=_PROXY))
        session.add(
            ProxyFundingModel(
                proxy_wallet=_PROXY,
                known_at=ts - timedelta(hours=1),
                funding_lookup_status="miss",
                funding_source="transfer_logs",
                first_funding_exact=None,
                payload={
                    "writer": "transfer_logs",
                    "writer_schema": "transfer_logs_v3",
                    "last_deposit_at": (ts - timedelta(hours=2)).isoformat(),
                },
            )
        )
        await session.flush()
        await sync_dune_identity(
            session,
            _FakeDuneClient(
                [_lookup_row(first_funded_by=None, first_funded_time=None, has_been_funded=False)]
            ),
        )
        rows = (
            (
                await session.execute(
                    select(ProxyFundingModel)
                    .where(ProxyFundingModel.proxy_wallet == _PROXY)
                    .order_by(ProxyFundingModel.known_at.desc())
                )
            )
            .scalars()
            .all()
        )
    await engine.dispose()
    latest = rows[0]
    assert latest.owner_address == _OWNER
    assert latest.funding_lookup_status == "miss"
    assert latest.funding_source == "transfer_logs"
    assert latest.first_funding_exact is None
    payload = json_object(latest.payload)
    assert payload is not None
    assert payload["writer_schema"] == "transfer_logs_v3"
    assert payload["last_deposit_at"] == (ts - timedelta(hours=2)).isoformat()


@pytest.mark.asyncio
async def test_sync_does_not_store_protocol_contract_as_first_funder() -> None:
    engine, factory, _ = await memory_factory()
    ts = stamp()
    async with factory() as session:
        session.add(trade_row(observation_id="obs-protocol", trade_ts=ts, wallet=_PROXY))
        await session.flush()
        await sync_dune_identity(session, _FakeDuneClient([_lookup_row(first_funded_by=_PROTOCOL)]))
        funding = (
            await session.execute(
                select(ProxyFundingModel).where(ProxyFundingModel.proxy_wallet == _PROXY)
            )
        ).scalar_one()
    await engine.dispose()
    assert funding.first_funding_exact is None
    assert funding.funding_lookup_status == "pending"
    payload = json_object(funding.payload)
    assert payload is not None
    assert payload.get("first_funder") is None
    assert payload["dune_protocol_first_funder"] == _PROTOCOL


def test_transfer_does_not_demote_curated_exact_first_fund() -> None:
    prior = ProxyFundingModel(
        proxy_wallet=_PROXY,
        known_at=stamp(),
        funding_lookup_status="hit",
        funding_source="dune",
        first_funding_exact=True,
        payload={
            "first_funder": _FUNDER,
            "first_funded_at": "2026-11-02T00:00:00+00:00",
            "exactness_reason": "dune_curated_first_fund",
        },
    )
    result = FundingLookupResult(
        status="hit",
        funding_source="transfer_logs",
        first_funding_exact=False,
        payload={"first_funder": "0x4444444444444444444444444444444444444444"},
        first_funder="0x4444444444444444444444444444444444444444",
    )
    kept = preserve_curated_first_fund(result, prior)
    assert kept.first_funding_exact is True
    assert kept.funding_source == "dune"
    assert kept.payload["first_funder"] == _FUNDER
    assert kept.payload["exactness_reason"] == "dune_curated_first_fund"
