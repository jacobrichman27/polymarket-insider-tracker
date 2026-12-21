#!/usr/bin/env python3
"""Disposable V2 Core spot-check: receipt locators + trade-time markets join.

Requires ``--i-am-using-disposable-db``. Never burn-in.

``--dry-run``: synthetic honesty/join suite (CI-safe).
Live path samples eligible ``trades`` (+ ``markets``) and writes a receipt under
``specs/010-featured-core-features/evidence/``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from polymarket_insider_tracker.ingestor.archive.core_v2_audit import (
    end_date_from_raw_market,
    gamma_join_issue,
    markets_join_leak,
    receipt_locator_issue,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url

_EVIDENCE = (
    Path(__file__).resolve().parents[1] / "specs" / "010-featured-core-features" / "evidence"
)

_RECEIPT_SELECT = text("""
    SELECT observation_id, receipt_status, log_index, block_number, onchain_direction,
           gamma_enrichment_status, condition_id, trade_ts, featuring_reason,
           price, size_shares
    FROM trades
    WHERE featuring_reason = 'eligible'
    ORDER BY trade_ts DESC
    LIMIT :limit_n
    """)

_JOIN_SELECT = text("""
    SELECT
      t.observation_id,
      t.trade_ts,
      t.condition_id,
      t.gamma_enrichment_status,
      latest.known_at AS latest_known_at,
      latest.question AS latest_question,
      latest.info_knowability_regime AS latest_regime,
      latest.raw_market_json AS latest_raw,
      asof.known_at AS asof_known_at,
      asof.question AS asof_question,
      asof.info_knowability_regime AS asof_regime,
      asof.raw_market_json AS asof_raw
    FROM (
      SELECT observation_id, trade_ts, condition_id, gamma_enrichment_status
      FROM trades
      WHERE featuring_reason = 'eligible'
        AND condition_id IS NOT NULL
      ORDER BY trade_ts DESC
      LIMIT :limit_n
    ) t
    LEFT JOIN LATERAL (
      SELECT known_at, question, info_knowability_regime, raw_market_json
      FROM markets m
      WHERE m.condition_id = t.condition_id
      ORDER BY known_at DESC
      LIMIT 1
    ) latest ON TRUE
    LEFT JOIN LATERAL (
      SELECT known_at, question, info_knowability_regime, raw_market_json
      FROM markets m
      WHERE m.condition_id = t.condition_id
        AND m.known_at <= t.trade_ts
      ORDER BY known_at DESC
      LIMIT 1
    ) asof ON TRUE
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    if args.dry_run:
        return _run_dry()
    if not args.database_url:
        return _fail("DATABASE_URL / --database-url is required for live V2 audit")
    return _run_live(args.database_url, limit=args.limit)


def _run_dry() -> int:
    report = _synthetic_report()
    bad = _issue_total(report)
    print(
        "dry_run ok "
        f"receipt_cases={report['receipt']['sampled']} "
        f"join_cases={report['markets_join']['sampled']} "
        f"violations={bad}"
    )
    return 0 if bad == 0 else 1


def _run_live(database_url: str, *, limit: int) -> int:
    try:
        url = normalize_database_url(database_url)
    except Exception as exc:
        return _fail(str(exc))
    engine = create_engine(url)
    try:
        report = _live_report(engine, limit=limit, host_hint=_host_hint(database_url))
    finally:
        engine.dispose()
    path = _write_receipt(report)
    bad = _issue_total(report)
    print(
        f"wrote {path} "
        f"receipt_violations={report['receipt']['violation_count']} "
        f"join_leaks={report['markets_join']['leak_count']} "
        f"gamma_issues={report['markets_join']['gamma_issue_count']}"
    )
    return 1 if bad else 0


def _issue_total(report: Mapping[str, Any]) -> int:
    joins = report["markets_join"]
    return (
        int(report["receipt"]["violation_count"])
        + int(joins["leak_count"])
        + int(joins.get("gamma_issue_count", 0))
    )


def _synthetic_report() -> dict[str, Any]:
    ts = datetime(2026, 11, 30, tzinfo=UTC)
    receipt_cases = [
        ("ok", 1, 10, "buy", None),
        ("partial", 2, 11, "unknown", None),
        ("failed", None, None, None, None),
        ("pending", None, None, None, None),
    ]
    receipt_violations = [
        issue
        for status, log_i, block, direction, _ in receipt_cases
        if (
            issue := receipt_locator_issue(
                status,
                log_index=log_i,
                block_number=block,
                onchain_direction=direction,
            )
        )
        is not None
    ]
    join_ok = markets_join_leak(
        trade_ts=ts,
        latest_known_at=ts - timedelta(hours=1),
        asof_known_at=ts - timedelta(hours=1),
        latest_question="Q",
        asof_question="Q",
        latest_regime="private_edge_possible",
        asof_regime="private_edge_possible",
    )
    planted = markets_join_leak(
        trade_ts=ts,
        latest_known_at=ts + timedelta(hours=1),
        asof_known_at=ts - timedelta(hours=1),
        latest_question="NEW",
        asof_question="OLD",
        latest_regime="x",
        asof_regime="y",
    )
    # Dry-run expects helpers to classify planted leak, then we count only unexpected.
    unexpected_join = 0 if planted == "question_leak" and join_ok is None else 1
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "dry_run",
        "receipt": {
            "sampled": len(receipt_cases),
            "violation_count": len(receipt_violations),
            "violations": receipt_violations,
        },
        "markets_join": {
            "sampled": 2,
            "leak_count": unexpected_join,
            "gamma_issue_count": 0,
            "planted_leak_code": planted,
            "leaks": [],
        },
        "notes": ["dry-run validates helper classification, not live cohort rates"],
    }


def _live_report(engine: Engine, *, limit: int, host_hint: str) -> dict[str, Any]:
    receipt = _audit_receipts(engine, limit=limit)
    joins = _audit_joins(engine, limit=limit)
    tape = _audit_tape(engine, limit=max(100, limit // 5))
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "live",
        "database_host_hint": host_hint,
        "receipt": receipt,
        "markets_join": joins,
        "tape_sample": tape,
        "notes": [
            "receipt: ok/partial require log_index+block_number; ok requires buy/sell direction",
            "markets join: latest-only vs known_at<=trade_ts; leak if latest after trade differs",
            "end_date sourced from markets.raw_market_json endDate when present",
        ],
    }


def _audit_receipts(engine: Engine, *, limit: int) -> dict[str, Any]:
    rows = _fetch(engine, _RECEIPT_SELECT, {"limit_n": limit})
    by_status: Counter[str] = Counter()
    violations: list[dict[str, Any]] = []
    for row in rows:
        status = str(row["receipt_status"] or "not_attempted")
        by_status[status] += 1
        issue = receipt_locator_issue(
            status,
            log_index=row["log_index"],
            block_number=row["block_number"],
            onchain_direction=row["onchain_direction"],
        )
        if issue is None:
            continue
        violations.append(
            {
                "observation_id": row["observation_id"],
                "receipt_status": status,
                "issue": issue,
            }
        )
    return {
        "sampled": len(rows),
        "by_status": dict(by_status),
        "violation_count": len(violations),
        "violations": violations[:50],
    }


def _audit_joins(engine: Engine, *, limit: int) -> dict[str, Any]:
    rows = _fetch(engine, _JOIN_SELECT, {"limit_n": limit})
    leaks = _collect_join_leaks(rows)
    gamma_issues = _collect_gamma_issues(rows)
    return {
        "sampled": len(rows),
        "leak_count": len(leaks),
        "leaks": leaks[:50],
        "gamma_issue_count": len(gamma_issues),
        "gamma_issues": gamma_issues[:50],
        "asof_end_date_present": _count_asof_end_dates(rows),
    }


def _collect_join_leaks(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [item for row in rows if (item := _join_leak_row(row)) is not None]


def _collect_gamma_issues(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [item for row in rows if (item := _gamma_issue_row(row)) is not None]


def _count_asof_end_dates(rows: Sequence[Mapping[str, Any]]) -> int:
    return sum(1 for row in rows if end_date_from_raw_market(row["asof_raw"]) is not None)


def _join_leak_row(row: Mapping[str, Any]) -> dict[str, Any] | None:
    leak = markets_join_leak(
        trade_ts=row["trade_ts"],
        latest_known_at=row["latest_known_at"],
        asof_known_at=row["asof_known_at"],
        latest_question=row["latest_question"],
        asof_question=row["asof_question"],
        latest_regime=row["latest_regime"],
        asof_regime=row["asof_regime"],
    )
    if leak is None:
        return None
    return {
        "observation_id": row["observation_id"],
        "issue": leak,
        "trade_ts": row["trade_ts"],
        "latest_known_at": row["latest_known_at"],
        "asof_known_at": row["asof_known_at"],
    }


def _gamma_issue_row(row: Mapping[str, Any]) -> dict[str, Any] | None:
    issue = gamma_join_issue(
        gamma_status=row["gamma_enrichment_status"],
        has_asof_row=row["asof_known_at"] is not None,
    )
    if issue is None:
        return None
    return {
        "observation_id": row["observation_id"],
        "issue": issue,
        "gamma_enrichment_status": row["gamma_enrichment_status"],
    }


def _audit_tape(engine: Engine, *, limit: int) -> dict[str, Any]:
    featured = _fetch(
        engine,
        text("""
            SELECT observation_id, trade_ts, condition_id, price, size_shares, featuring_reason
            FROM trades WHERE featuring_reason = 'eligible'
            ORDER BY trade_ts DESC LIMIT :limit_n
            """),
        {"limit_n": limit},
    )
    other = _fetch(
        engine,
        text("""
            SELECT observation_id, trade_ts, condition_id, price, size_shares, featuring_reason
            FROM trades
            WHERE featuring_reason IS DISTINCT FROM 'eligible'
            ORDER BY trade_ts DESC LIMIT :limit_n
            """),
        {"limit_n": limit},
    )
    issues = [_tape_issue(row) for row in featured + other]
    bad = [item for item in issues if item is not None]
    return {
        "featured_sampled": len(featured),
        "non_featured_sampled": len(other),
        "issue_count": len(bad),
        "issues": bad[:50],
    }


def _tape_issue(row: Mapping[str, Any]) -> dict[str, Any] | None:
    required = ("observation_id", "trade_ts", "condition_id", "price", "size_shares")
    missing = [key for key in required if row.get(key) is None]
    if not missing:
        return None
    return {"observation_id": row.get("observation_id"), "missing": missing}


def _fetch(engine: Engine, statement: Any, params: Mapping[str, Any]) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(statement, dict(params))
        return [dict(row) for row in result.mappings()]


def _write_receipt(report: dict[str, Any]) -> Path:
    _EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = _EVIDENCE / f"core-v2-join-honesty-{stamp}.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def _host_hint(url: str) -> str:
    try:
        return urlsplit(url).hostname or "unknown"
    except Exception:
        return "unknown"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    if "--database-url" not in sys.argv and os.environ.get("DATABASE_URL"):
        sys.argv.extend(["--database-url", os.environ["DATABASE_URL"]])
    raise SystemExit(main())
