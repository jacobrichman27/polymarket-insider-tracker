"""ARCHIVE_FEATURE_VERSION pin reporting / expect latch."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from polymarket_insider_tracker.archive_defaults import DEFAULT_FEATURE_VERSION
from polymarket_insider_tracker.archive_feature_pin import (
    feature_version_source,
    mismatch_message,
)

_ROOT = Path(__file__).resolve().parents[2]
_REMATERIALIZE = _ROOT / "scripts" / "core_rematerialize_snapshots.py"


def test_mismatch_message_only_when_expect_differs() -> None:
    assert mismatch_message("b.v3", expect="") is None
    assert mismatch_message("b.v3", expect="b.v3") is None
    message = mismatch_message("b.v2", expect="b.v3")
    assert message is not None
    assert "b.v2" in message and "b.v3" in message


def test_feature_version_source_reports_default_or_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ARCHIVE_FEATURE_VERSION", raising=False)
    assert feature_version_source() == f"default:{DEFAULT_FEATURE_VERSION}"
    monkeypatch.setenv("ARCHIVE_FEATURE_VERSION", "b.v9")
    assert feature_version_source() == "env:ARCHIVE_FEATURE_VERSION"


def test_rematerialize_refuses_expect_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARCHIVE_FEATURE_VERSION", raising=False)
    completed = subprocess.run(
        [
            sys.executable,
            str(_REMATERIALIZE),
            "--i-am-using-disposable-db",
            "--expect-feature-version",
            "not-the-default-pin",
            "--dry-run",
            "--database-url",
            "postgresql+psycopg://unused/unused",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=_ROOT,
    )
    assert completed.returncode != 0
    assert "expect-feature-version" in (completed.stderr + completed.stdout)
