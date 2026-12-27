"""Archive and profiler HTTP providers close without contacting RPC."""

from __future__ import annotations

import pytest

from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
    build_transfer_funding_runner,
)
from polymarket_insider_tracker.ingestor.archive.receipt_decode import build_http_receipt_fetcher
from polymarket_insider_tracker.profiler.chain import PolygonClient
from tests.fakes.web3 import FakeAsyncWeb3


@pytest.mark.asyncio
async def test_receipt_fetcher_aclose_is_idempotent() -> None:
    fetcher = build_http_receipt_fetcher("http://127.0.0.1:9")
    await fetcher.aclose()
    await fetcher.aclose()


@pytest.mark.asyncio
async def test_funding_runner_aclose_closes_owned_providers() -> None:
    runner = build_transfer_funding_runner("http://127.0.0.1:9")
    await runner.aclose()


@pytest.mark.asyncio
async def test_polygon_client_skips_close_for_injected_web3() -> None:
    client = PolygonClient("http://127.0.0.1:9", web3=FakeAsyncWeb3())
    await client.aclose()


@pytest.mark.asyncio
async def test_polygon_client_closes_owned_http_provider() -> None:
    client = PolygonClient("http://127.0.0.1:9")
    await client.aclose()


@pytest.mark.asyncio
async def test_polygon_client_closes_owned_fallback_provider() -> None:
    client = PolygonClient("http://127.0.0.1:9", fallback_rpc_url="http://127.0.0.1:9")
    await client.aclose()
