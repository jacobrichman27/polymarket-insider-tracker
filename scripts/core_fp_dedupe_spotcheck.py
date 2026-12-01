#!/usr/bin/env python3
"""Disposable spot-check for Core fingerprint match-once denominators (010 T027).

Requires ``--i-am-using-disposable-db``. Never point at burn-in. Writes a receipt under
``specs/010-featured-core-features/evidence/`` unless ``--dry-run``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from polymarket_insider_tracker.ingestor.archive.single_trade_core import match_once_notionals

_EVIDENCE = (
    Path(__file__).resolve().parents[1] / "specs" / "010-featured-core-features" / "evidence"
)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    sample = [
        ("fp-shared", Decimal("1000")),
        ("fp-shared", Decimal("1000")),
        ("fp-other", Decimal("250")),
    ]
    once = match_once_notionals(sample)
    receipt = {
        "checked_at": datetime.now(UTC).isoformat(),
        "input_rows": len(sample),
        "match_once_count": len(once),
        "match_once_notionals": [str(value) for value in once],
        "dry_run": bool(args.dry_run),
    }
    if args.dry_run:
        print(f"dry_run ok match_once_count={len(once)}")
        return 0
    _EVIDENCE.mkdir(parents=True, exist_ok=True)
    path = _EVIDENCE / f"fp-dedupe-spotcheck-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path}")
    return 0


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
