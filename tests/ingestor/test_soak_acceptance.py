"""Fixed soak acceptance checks."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine, insert

from polymarket_insider_tracker.ingestor.archive.soak_acceptance import (
    after_stop_report,
    before_start_report,
    main,
    probe_funding_logs_provider,
)
from polymarket_insider_tracker.storage.models import (
    ArchiveWalletModel,
    Base,
    EnrichmentWorkItemModel,
    ProxyFundingModel,
)

_MARK = datetime(2026, 12, 28, 0, 0, tzinfo=UTC)
_ENV = {
    "POLYGON_RPC_URL": "https://polygon-mainnet.g.alchemy.com/v2/secret",
    "POLYGON_FALLBACK_RPC_URL": "https://logs.example/key",
}


def _client(status: int, body: object) -> httpx.Client:
    def handle(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_provider_probe_reports_host_only() -> None:
    with _client(200, {"result": "0x10"}) as client:
        report = probe_funding_logs_provider(_ENV, client=client)
    assert report == {"ok": True, "host": "logs.example", "head_block": 16}
    with _client(503, {}) as client:
        failed = probe_funding_logs_provider(_ENV, client=client)
    assert failed == {"ok": False, "host": "logs.example", "error": "HTTPStatusError"}
    with _client(200, {"error": {}}) as client:
        assert probe_funding_logs_provider(_ENV, client=client)["error"] == "ValueError"
    assert probe_funding_logs_provider({})["ok"] is False


def test_soak_reports_queue_funding_and_walks() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    later = _MARK + timedelta(minutes=10)
    with engine.begin() as conn:
        conn.execute(
            insert(EnrichmentWorkItemModel),
            [
                {
                    "observation_id": "a",
                    "trade_ts": _MARK,
                    "enrichment_budget_version": "b.v1",
                    "trigger": "regime_upgrade",
                    "status": "pending",
                    "enqueued_at": _MARK,
                }
            ],
        )
        conn.execute(
            insert(ProxyFundingModel),
            [
                {"proxy_wallet": "w1", "known_at": _MARK, "funding_lookup_status": "miss"},
                {"proxy_wallet": "w2", "known_at": _MARK, "funding_lookup_status": "partial"},
            ],
        )
        conn.execute(
            insert(ArchiveWalletModel),
            [
                {"proxy_wallet": "w1", "known_at": _MARK, "wallet_hydrate_status": "partial"},
                {"proxy_wallet": "w1", "known_at": later, "wallet_hydrate_status": "hit"},
                {"proxy_wallet": "w2", "known_at": _MARK, "wallet_hydrate_status": "hit"},
            ],
        )
        with _client(200, {"result": "0x1"}) as client:
            before = before_start_report(conn, _ENV, now=later, client=client)
        after = after_stop_report(conn, mark=_MARK, now=later)
    assert before["leftover_queue"]["regime_upgrade"]["pending"] == 1
    assert after["queue"]["regime_upgrade"]["oldest_wait_seconds"] == 600
    assert after["funding"]["completed_share"] == 0.5
    assert after["hydrate_walks"] == {
        "wallets": 2,
        "walks": 3,
        "mean": 1.5,
        "max": 2,
        "wallets_walked_more_than_once": 1,
    }
    engine.dispose()


def test_cli_hides_connection_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["after", "--mark", _MARK.isoformat()]) == 0
    assert json.loads(capsys.readouterr().out) == {"soak_acceptance": "after", "error": "KeyError"}
