"""Disposable §2 Core recompute spot-check harness (dry latch only in CI)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "core_field_recompute_spotcheck.py"


def test_recompute_spotcheck_refuses_without_disposable_latch() -> None:
    completed = subprocess.run(
        [sys.executable, str(_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        cwd=_ROOT,
    )
    assert completed.returncode != 0
    assert "i-am-using-disposable-db" in (completed.stderr + completed.stdout)


def test_recompute_spotcheck_dry_run_with_latch_exits_zero() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(_SCRIPT),
            "--i-am-using-disposable-db",
            "--dry-run",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=_ROOT,
    )
    assert completed.returncode == 0
    assert "dry_run ok" in completed.stdout
    assert "mismatches=0" in completed.stdout
