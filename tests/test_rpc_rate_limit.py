"""Unit tests for RPC rate-limit detection and mid-run logging."""

from __future__ import annotations

import logging
import time

import pytest
from multidict import CIMultiDict, CIMultiDictProxy

from polymarket_insider_tracker.rpc_rate_limit import (
    WARN_COOLDOWN_SECONDS,
    exception_looks_like_rate_limit,
    rate_limit_detail,
    reset_rate_limit_warn_state,
    warn_rpc_rate_limit,
)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Too Many Requests", True),
        ("Alchemy: Monthly capacity exceeded your compute units", True),
        ("rate limit exceeded", True),
        ("HTTP 429 from provider", True),
        ("error code -32005", True),
        ("connection reset by peer", False),
        ("History has been pruned", False),
    ],
)
def test_exception_looks_like_rate_limit(message: str, expected: bool) -> None:
    assert exception_looks_like_rate_limit(RuntimeError(message)) is expected


def test_warn_rpc_rate_limit_emits_stable_marker(caplog: pytest.LogCaptureFixture) -> None:
    reset_rate_limit_warn_state()
    with caplog.at_level(logging.WARNING, logger="polymarket_insider_tracker.rpc_rate_limit"):
        hit = warn_rpc_rate_limit(
            provider="Alchemy",
            method="eth_getLogs",
            exc=RuntimeError("429 Too Many Requests"),
        )
    assert hit is True
    assert any("RPC_RATE_LIMIT" in r.message for r in caplog.records)
    assert any("provider=Alchemy" in r.message for r in caplog.records)
    assert any("method=eth_getLogs" in r.message for r in caplog.records)


def test_warn_rpc_rate_limit_ignores_non_rate_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reset_rate_limit_warn_state()
    with caplog.at_level(logging.WARNING, logger="polymarket_insider_tracker.rpc_rate_limit"):
        hit = warn_rpc_rate_limit(
            provider="Primary",
            method="eth_call",
            exc=RuntimeError("execution reverted"),
        )
    assert hit is False
    assert not any("RPC_RATE_LIMIT" in r.message for r in caplog.records)


def test_aiohttp_client_response_error_429_detected() -> None:
    from aiohttp import ClientResponseError, RequestInfo
    from yarl import URL

    info = RequestInfo(
        url=URL("https://polygon-mainnet.g.alchemy.com/v2/SECRET"),
        method="POST",
        headers=CIMultiDictProxy(CIMultiDict[str]()),
        real_url=URL("https://polygon-mainnet.g.alchemy.com/v2/SECRET"),
    )
    exc = ClientResponseError(
        request_info=info,
        history=(),
        status=429,
        message="Too Many Requests",
        headers=None,
    )
    assert exception_looks_like_rate_limit(exc) is True
    assert "status=429" in rate_limit_detail(exc)


def test_warn_rpc_rate_limit_cooldown_suppresses_and_counts(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_rate_limit_warn_state()
    clock = {"t": 1000.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["t"])
    with caplog.at_level(logging.WARNING, logger="polymarket_insider_tracker.rpc_rate_limit"):
        assert warn_rpc_rate_limit(
            provider="Alchemy",
            method="eth_call",
            exc=RuntimeError("rate limit"),
        )
        clock["t"] += 5.0
        assert warn_rpc_rate_limit(
            provider="Alchemy",
            method="eth_call",
            exc=RuntimeError("rate limit"),
        )
        clock["t"] += 5.0
        assert warn_rpc_rate_limit(
            provider="Alchemy",
            method="eth_call",
            exc=RuntimeError("rate limit"),
        )
        first_wave = [r for r in caplog.records if "RPC_RATE_LIMIT" in r.message]
        assert len(first_wave) == 1
        assert "suppressed_since_last" not in first_wave[0].message

        clock["t"] += WARN_COOLDOWN_SECONDS
        assert warn_rpc_rate_limit(
            provider="Alchemy",
            method="eth_call",
            exc=RuntimeError("rate limit"),
        )
    lines = [r.message for r in caplog.records if "RPC_RATE_LIMIT" in r.message]
    assert len(lines) == 2
    assert "suppressed_since_last=2" in lines[1]
