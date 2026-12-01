#!/usr/bin/env python3
"""Disposable §2 Core recompute-vs-stored spot-check (010 V1).

Requires ``--i-am-using-disposable-db``. Never point at burn-in.

``--dry-run``: synthetic edge suite (CI-safe, no Postgres).
Live path: load ``trade_features.payload["core"]``, recompute from admitted
``trades`` (+ FP match-once prior-24h denominators), write a receipt under
``specs/010-featured-core-features/evidence/``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from polymarket_insider_tracker.ingestor.archive.single_trade_core import (
    SingleTradeCoreInputs,
    compare_core_fields,
    match_once_notionals,
    produce_single_trade_core,
    stringify_core_fields,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url

_EVIDENCE = (
    Path(__file__).resolve().parents[1] / "specs" / "010-featured-core-features" / "evidence"
)

_FEATURES_SELECT = text("""
    SELECT
      tf.observation_id,
      tf.order_as_of_contract,
      tf.payload,
      t.side,
      t.price,
      t.size_shares,
      t.notional_usdc,
      t.trade_ts,
      t.condition_id
    FROM trade_features tf
    JOIN trades t ON t.observation_id = tf.observation_id
    WHERE tf.payload -> 'core' IS NOT NULL
    ORDER BY t.trade_ts DESC
    LIMIT :limit_n
    """)

_WINDOW_SELECT = text("""
    SELECT fill_fingerprint, notional_usdc
    FROM trades
    WHERE condition_id = :condition_id
      AND trade_ts >= :window_start
      AND trade_ts < :trade_ts
      AND fill_fingerprint IS NOT NULL
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    if args.dry_run:
        return _run_dry()
    if not args.database_url:
        return _fail("DATABASE_URL / --database-url is required for live recompute")
    return _run_live(args.database_url, limit=args.limit)


def _run_dry() -> int:
    report = _synthetic_edge_report()
    mismatch_n = len(report["mismatches"])
    print(f"dry_run ok cases={report['case_count']} mismatches={mismatch_n}")
    return 0 if mismatch_n == 0 else 1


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
    print(f"wrote {path} rows={report['row_count']} mismatches={len(report['mismatches'])}")
    return 1 if report["mismatches"] else 0


def _synthetic_edge_report() -> dict[str, Any]:
    mismatches: list[dict[str, Any]] = []
    for case in _edge_cases():
        result = produce_single_trade_core(case["inputs"])
        field_diffs = compare_core_fields(case["expected_fields"], result.values)
        status_ok = result.status == case["expected_status"]
        if field_diffs or not status_ok:
            mismatches.append(
                {
                    "case": case["name"],
                    "status_ok": status_ok,
                    "observed_status": result.status,
                    "field_diffs": field_diffs,
                }
            )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "dry_run",
        "case_count": len(_edge_cases()),
        "mismatches": mismatches,
        "notes": ["secs_to_deadline live path still null until V2 markets end_date join"],
    }


def _edge_cases() -> list[dict[str, Any]]:
    ts = datetime(2026, 11, 30, tzinfo=UTC)
    shared = match_once_notionals(
        [("fp-shared", Decimal("100")), ("fp-shared", Decimal("100")), ("fp-b", Decimal("50"))]
    )
    return [
        {
            "name": "buy_happy",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("0.25"),
                size_shares=Decimal("100"),
                notional_usdc=Decimal("25"),
                exposure_increases=True,
                trade_ts=ts,
                end_date=ts + timedelta(hours=2),
                market_notionals_fp_once=[Decimal("10"), Decimal("20")],
                market_volume_fp_once=Decimal("30"),
            ),
            "expected_status": "ok",
            "expected_fields": {
                "bet_outcome_prob": Decimal("0.25"),
                "payoff_multiple": Decimal("4.000000"),
                "max_profit_usdc": Decimal("75.000000"),
                "size_vs_market_median_24h": Decimal("1.666667"),
                "size_vs_volume_24h": Decimal("0.833333"),
                "secs_to_deadline": 7200.0,
            },
        },
        {
            "name": "sell_nulls_prob_family",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("0.40"),
                size_shares=Decimal("50"),
                notional_usdc=Decimal("20"),
                exposure_increases=False,
                trade_ts=ts,
                end_date=ts + timedelta(hours=1),
                market_notionals_fp_once=[Decimal("10")],
                market_volume_fp_once=Decimal("10"),
            ),
            "expected_status": "ok",
            "expected_fields": {
                "bet_outcome_prob": None,
                "payoff_multiple": None,
                "max_profit_usdc": None,
                "size_vs_market_median_24h": Decimal("2.000000"),
                "size_vs_volume_24h": Decimal("2.000000"),
                "secs_to_deadline": 3600.0,
            },
        },
        {
            "name": "price_zero_nulls_payoff",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("0"),
                size_shares=Decimal("10"),
                notional_usdc=Decimal("0"),
                exposure_increases=True,
                trade_ts=ts,
                end_date=None,
                market_notionals_fp_once=[],
                market_volume_fp_once=None,
            ),
            "expected_status": "ok",
            "expected_fields": {
                "bet_outcome_prob": Decimal("0"),
                "payoff_multiple": None,
                "max_profit_usdc": Decimal("10.000000"),
                "size_vs_market_median_24h": None,
                "size_vs_volume_24h": None,
                "secs_to_deadline": None,
            },
        },
        {
            "name": "price_one_zero_profit",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("1"),
                size_shares=Decimal("8"),
                notional_usdc=Decimal("8"),
                exposure_increases=True,
                trade_ts=ts,
                end_date=None,
                market_notionals_fp_once=[Decimal("8")],
                market_volume_fp_once=Decimal("8"),
            ),
            "expected_status": "ok",
            "expected_fields": {
                "bet_outcome_prob": Decimal("1"),
                "payoff_multiple": Decimal("1.000000"),
                "max_profit_usdc": Decimal("0.000000"),
                "size_vs_market_median_24h": Decimal("1.000000"),
                "size_vs_volume_24h": Decimal("1.000000"),
                "secs_to_deadline": None,
            },
        },
        {
            "name": "shared_fp_denominator",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("0.5"),
                size_shares=Decimal("20"),
                notional_usdc=Decimal("10"),
                exposure_increases=True,
                trade_ts=ts,
                end_date=None,
                market_notionals_fp_once=shared,
                market_volume_fp_once=sum(shared, start=Decimal(0)),
            ),
            "expected_status": "ok",
            "expected_fields": {
                "bet_outcome_prob": Decimal("0.5"),
                "payoff_multiple": Decimal("2.000000"),
                "max_profit_usdc": Decimal("10.000000"),
                "size_vs_market_median_24h": Decimal("0.133333"),
                "size_vs_volume_24h": Decimal("0.066667"),
                "secs_to_deadline": None,
            },
        },
        {
            "name": "wash_reject",
            "inputs": SingleTradeCoreInputs(
                price=Decimal("0.5"),
                size_shares=Decimal("10"),
                notional_usdc=Decimal("5"),
                exposure_increases=True,
                trade_ts=ts,
                end_date=None,
                market_notionals_fp_once=[Decimal("5")],
                market_volume_fp_once=Decimal("5"),
                wash_cleaned_denominator=True,
            ),
            "expected_status": "rejected_wash_denominator",
            "expected_fields": {
                "bet_outcome_prob": None,
                "payoff_multiple": None,
                "max_profit_usdc": None,
                "size_vs_market_median_24h": None,
                "size_vs_volume_24h": None,
                "secs_to_deadline": None,
            },
        },
    ]


def _live_report(engine: Engine, *, limit: int, host_hint: str) -> dict[str, Any]:
    rows = _load_feature_rows(engine, limit=limit)
    mismatches: list[dict[str, Any]] = []
    for row in rows:
        observed = _stored_core_fields(row["payload"])
        recomputed = _recompute_row(engine, row)
        diffs = compare_core_fields(recomputed.values, observed)
        status_obs = _stored_core_status(row["payload"])
        if diffs or recomputed.status != status_obs:
            mismatches.append(
                {
                    "observation_id": row["observation_id"],
                    "order_as_of_contract": row["order_as_of_contract"],
                    "field_diffs": diffs,
                    "expected_status": recomputed.status,
                    "observed_status": status_obs,
                    "expected": stringify_core_fields(recomputed.values),
                    "observed": stringify_core_fields(observed),
                }
            )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "live",
        "database_host_hint": host_hint,
        "row_count": len(rows),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:50],
        "notes": [
            "end_date not joined yet; secs_to_deadline recomputed as null (matches enrichment_arms)",
            "denominators use fill_fingerprint match-once prior-24h admitted tape",
        ],
    }


def _load_feature_rows(engine: Engine, *, limit: int) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(_FEATURES_SELECT, {"limit_n": limit})
        return [dict(row._mapping) for row in result]


def _recompute_row(engine: Engine, row: Mapping[str, Any]) -> Any:
    notionals = _window_notionals(
        engine,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
    )
    volume = sum(notionals, start=Decimal(0)) if notionals else None
    side = str(row["side"] or "")
    return produce_single_trade_core(
        SingleTradeCoreInputs(
            price=Decimal(str(row["price"])),
            size_shares=Decimal(str(row["size_shares"])),
            notional_usdc=Decimal(str(row["notional_usdc"])),
            exposure_increases=side.upper() == "BUY",
            trade_ts=row["trade_ts"],
            end_date=None,
            market_notionals_fp_once=notionals,
            market_volume_fp_once=volume,
            wash_cleaned_denominator=False,
        )
    )


def _window_notionals(engine: Engine, *, condition_id: str, trade_ts: datetime) -> list[Decimal]:
    window_start = trade_ts - timedelta(hours=24)
    with engine.connect() as conn:
        result = conn.execute(
            _WINDOW_SELECT,
            {
                "condition_id": condition_id,
                "window_start": window_start,
                "trade_ts": trade_ts,
            },
        )
        pairs = [
            (str(fp), Decimal(str(n))) for fp, n in result.all() if fp is not None and n is not None
        ]
    return match_once_notionals(pairs)


def _stored_core_fields(payload: object) -> dict[str, Any]:
    core = _core_object(payload)
    fields = core.get("fields") if core else None
    if not isinstance(fields, dict):
        return {}
    return dict(fields)


def _stored_core_status(payload: object) -> str | None:
    core = _core_object(payload)
    if core is None:
        return None
    status = core.get("status")
    return str(status) if status is not None else None


def _core_object(payload: object) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    core = payload.get("core")
    return core if isinstance(core, dict) else None


def _write_receipt(report: dict[str, Any]) -> Path:
    _EVIDENCE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = _EVIDENCE / f"core-field-recompute-{stamp}.json"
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
