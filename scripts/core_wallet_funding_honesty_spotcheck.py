#!/usr/bin/env python3
"""Disposable wallet/funding honesty spot-check (010-equivalent A-013/A-014).

Requires ``--i-am-using-disposable-db``. Never burn-in.

``--dry-run``: synthetic dualism / stub-success suite (CI-safe).
Live path samples featured trades + latest wallets/proxy_funding rows and writes
a receipt under ``specs/010-featured-core-features/evidence/``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from polymarket_insider_tracker.ingestor.archive.wallet_funding_honesty import (
    HonestyIssue,
    cohort_honesty_issues,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url

_EVIDENCE = (
    Path(__file__).resolve().parents[1] / "specs" / "010-featured-core-features" / "evidence"
)

# Honesty audit joins the *latest* wallet/funding dimension row for the proxy.
# Trade-time rematerialize (known_at <= trade_ts) is a separate analysis contract;
# stub→real upgrades write observe-time known_at and must not be hidden by as-of joins.
_COHORT_SELECT = text("""
    SELECT
      t.observation_id,
      t.proxy_wallet,
      t.trade_ts,
      t.wallet_hydrate_status,
      t.funding_lookup_status,
      w.payload AS hydrate_payload,
      w.wallet_hydrate_status AS wallet_dim_status,
      f.payload AS funding_payload,
      f.funding_lookup_status AS funding_dim_status
    FROM trades t
    LEFT JOIN LATERAL (
      SELECT payload, wallet_hydrate_status
      FROM wallets
      WHERE proxy_wallet = t.proxy_wallet
      ORDER BY known_at DESC
      LIMIT 1
    ) w ON TRUE
    LEFT JOIN LATERAL (
      SELECT payload, funding_lookup_status
      FROM proxy_funding
      WHERE proxy_wallet = t.proxy_wallet
      ORDER BY known_at DESC
      LIMIT 1
    ) f ON TRUE
    WHERE t.featuring_reason = 'eligible'
    ORDER BY t.trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    if args.dry_run:
        return _run_dry()
    if not args.database_url:
        return _fail("DATABASE_URL / --database-url is required for live honesty audit")
    return _run_live(args.database_url, limit=args.limit)


def _run_dry() -> int:
    report = _synthetic_report()
    violations = len(report["issues"])
    print(f"dry_run ok cases={report['case_count']} violations={violations}")
    return 0 if violations == 0 else 1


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
    print(f"wrote {path} rows={report['row_count']} violations={report['violation_count']}")
    return 1 if report["violation_count"] else 0


def _synthetic_report() -> dict[str, Any]:
    cases = _edge_cases()
    issues: list[dict[str, str]] = []
    for case in cases:
        observed = cohort_honesty_issues([case["row"]])
        codes = {issue.code for issue in observed}
        if codes != set(case["expected_codes"]):
            issues.append(
                {
                    "case": case["name"],
                    "expected": ",".join(sorted(case["expected_codes"])),
                    "observed": ",".join(sorted(codes)),
                }
            )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "dry_run",
        "case_count": len(cases),
        "issues": issues,
        "notes": [
            "stub payload must not claim hit/ok/partial/miss success",
            "lifetime↔archive hybrids require both path labels",
            "featured cohort must carry hydrate + funding status strata",
        ],
    }


def _edge_cases() -> list[dict[str, Any]]:
    return [
        {
            "name": "clean_hit_miss",
            "row": {
                "wallet_hydrate_status": "hit",
                "funding_lookup_status": "miss",
                "hydrate_payload": {"source": "data_api_v2"},
                "funding_payload": {"writer": "transfer_logs"},
                "lifetime_path_labeled": True,
                "archive_path_labeled": True,
            },
            "expected_codes": [],
        },
        {
            "name": "stub_hydrate_success",
            "row": {
                "wallet_hydrate_status": "hit",
                "funding_lookup_status": "pending",
                "hydrate_payload": {"source": "data_api_stub"},
                "funding_payload": {"writer": "transfer_logs_stub"},
                "lifetime_path_labeled": True,
                "archive_path_labeled": True,
            },
            "expected_codes": ["stub_hydrate_success"],
        },
        {
            "name": "unlabeled_hybrid",
            "row": {
                "wallet_hydrate_status": "partial",
                "funding_lookup_status": "pending",
                "hydrate_payload": {"source": "data_api_v2"},
                "funding_payload": {"writer": "transfer_logs_stub"},
                "lifetime_path_labeled": True,
                "archive_path_labeled": False,
            },
            "expected_codes": ["unlabeled_lifetime_archive_hybrid"],
        },
    ]


def _live_report(engine: Engine, *, limit: int, host_hint: str) -> dict[str, Any]:
    rows = _load_cohort(engine, limit=limit)
    mapped = [_map_row(row) for row in rows]
    issues = cohort_honesty_issues(mapped)
    hydrate = _status_counts(mapped, "wallet_hydrate_status")
    funding = _status_counts(mapped, "funding_lookup_status")
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "live",
        "database_host_hint": host_hint,
        "row_count": len(mapped),
        "violation_count": len(issues),
        "issues": [_issue_dict(issue) for issue in issues[:50]],
        "hydrate_status_counts": dict(hydrate),
        "funding_status_counts": dict(funding),
        "notes": [
            "010-equivalent honesty: stratify hydrate/funding; reject stub success",
            "joins latest wallets/proxy_funding by known_at (observe-time upgrade path)",
            "pending stub rates alone do not close A-013/A-014",
            "Transfer + Data API hydrate runners wired for enrichment drain/workers",
        ],
    }


def _load_cohort(engine: Engine, *, limit: int) -> list[Mapping[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(_COHORT_SELECT, {"limit_n": limit})
        return [dict(row) for row in result.mappings()]


def _map_row(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "wallet_hydrate_status": row.get("wallet_hydrate_status") or row.get("wallet_dim_status"),
        "funding_lookup_status": row.get("funding_lookup_status") or row.get("funding_dim_status"),
        "hydrate_payload": row.get("hydrate_payload"),
        "funding_payload": row.get("funding_payload"),
        "lifetime_path_labeled": True,
        "archive_path_labeled": True,
    }


def _status_counts(mapped: Sequence[Mapping[str, Any]], key: str) -> Counter[str]:
    return Counter(str(row.get(key) or "null") for row in mapped)


def _issue_dict(issue: HonestyIssue) -> dict[str, str]:
    return {"code": issue.code, "detail": issue.detail}


def _write_receipt(report: Mapping[str, Any]) -> Path:
    _EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = _EVIDENCE / f"wallet-funding-honesty-{stamp}.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def _host_hint(database_url: str) -> str:
    return urlsplit(database_url).hostname or "unknown"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--limit", type=int, default=500)
    return parser


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
