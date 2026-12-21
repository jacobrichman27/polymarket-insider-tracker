#!/usr/bin/env python3
"""Export disposable-cohort honesty rates for featured enrichment (T060).

Reads a Postgres tape (never the configured burn-in DB unless you deliberately
point DATABASE_URL there — refuse by requiring --i-am-using-disposable-db).
Writes JSON under specs/007-featured-enrichment/evidence/ by default.

Not part of verify.py / CI.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from polymarket_insider_tracker.ingestor.archive.audit_cohort import (
    build_audit_report,
    rows_from_mappings,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = (
    REPOSITORY_ROOT / "specs" / "007-featured-enrichment" / "evidence" / "cohort-audit-latest.json"
)

_SELECT = text("""
    SELECT
      observation_id,
      transaction_hash,
      token_id,
      proxy_wallet,
      side,
      price,
      size_shares,
      receipt_status,
      onchain_direction,
      log_index,
      block_number,
      fill_fingerprint,
      fingerprint_version
    FROM trades
    WHERE featuring_reason = 'eligible'
       OR receipt_status IN ('ok', 'partial', 'pending', 'failed', 'skipped_budget')
    ORDER BY trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    if not args.database_url:
        return _fail("DATABASE_URL / --database-url is required")
    try:
        url = normalize_database_url(args.database_url)
    except Exception as exc:
        return _fail(str(exc))
    engine = create_engine(url)
    try:
        rows = _load_rows(engine, limit=args.limit)
    finally:
        engine.dispose()
    report = build_audit_report(rows, fingerprint_version=args.fingerprint_version)
    payload = _payload(report.to_dict(), database_url_host=_host_hint(args.database_url))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"wrote": str(out), "row_count": report.row_count, "notes": report.notes}))
    return 0


def _load_rows(engine: Engine, *, limit: int) -> list[Any]:
    with engine.connect() as conn:
        result = conn.execute(_SELECT, {"limit_n": limit})
        mappings = [dict(row) for row in result.mappings()]
    return list(rows_from_mappings(mappings))


def _payload(report: dict[str, Any], *, database_url_host: str) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "database_host_hint": database_url_host,
        "report": report,
        "task": "T060",
        "backlog": ["A-003", "A-004", "A-005", "A-006"],
    }


def _host_hint(url: str) -> str:
    try:
        from urllib.parse import urlsplit

        return urlsplit(url).hostname or "unknown"
    except Exception:
        return "unknown"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default="",
        help="Scratch Postgres URL (also reads env DATABASE_URL if empty via caller)",
    )
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--fingerprint-version", default="b.v2")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--i-am-using-disposable-db",
        action="store_true",
        help="Required safety latch: never run against burn-in without intent",
    )
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    import os

    if "--database-url" not in sys.argv and os.environ.get("DATABASE_URL"):
        sys.argv.extend(["--database-url", os.environ["DATABASE_URL"]])
    raise SystemExit(main())
