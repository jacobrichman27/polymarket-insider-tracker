"""Disposable Core rematerialize harness (dry latch only in CI)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "core_rematerialize_snapshots.py"


def test_rematerialize_refuses_without_disposable_latch() -> None:
    completed = subprocess.run(
        [sys.executable, str(_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        cwd=_ROOT,
    )
    assert completed.returncode != 0
    assert "i-am-using-disposable-db" in (completed.stderr + completed.stdout)
