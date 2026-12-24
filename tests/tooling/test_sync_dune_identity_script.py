"""Dune identity sync script refuses unsafe writes."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sync_dune_identity.py"


def test_sync_script_requires_disposable_flag() -> None:
    result = subprocess.run(
        [sys.executable, str(_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "ARCHIVE_DUNE_API_KEY": "should-not-print"},
    )
    assert result.returncode == 2
    assert "disposable-db" in result.stderr
    assert "should-not-print" not in result.stderr
    assert "should-not-print" not in result.stdout


def test_sync_script_refuses_live_warehouse() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT),
            "--i-am-using-disposable-db",
            "--database-url",
            "postgresql+psycopg://tracker:dev_password@localhost:5432/polymarket_tracker",
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "ARCHIVE_DUNE_API_KEY": "should-not-print"},
    )
    assert result.returncode == 2
    assert "polymarket_tracker" in result.stderr
    assert "should-not-print" not in result.stderr


def test_sync_script_fails_closed_without_dune_key() -> None:
    env = {key: value for key, value in os.environ.items() if key != "ARCHIVE_DUNE_API_KEY"}
    result = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT),
            "--i-am-using-disposable-db",
            "--database-url",
            "postgresql+psycopg://tracker:dev_password@localhost:5432/featuring_audit_scratch",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 2
    assert "ARCHIVE_DUNE_API_KEY" in result.stderr
