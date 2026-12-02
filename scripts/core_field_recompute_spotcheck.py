#!/usr/bin/env python3
"""Disposable Core recompute-vs-stored spot-check (single-trade + market-context).

Requires ``--i-am-using-disposable-db``. Never point at burn-in.

``--dry-run``: synthetic edge suite (CI-safe, no Postgres).
Live path: load ``trade_features.payload["core"]``, recompute from admitted
``trades`` (+ FP match-once windows + trade-time markets), write a receipt under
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

from polymarket_insider_tracker.archive_feature_pin import (
    mismatch_message,
    report_feature_version,
)
from polymarket_insider_tracker.config import ArchiveSettings
from polymarket_insider_tracker.ingestor.archive.core_bias import combine_producer_results
from polymarket_insider_tracker.ingestor.archive.core_producers import ProducerResult
from polymarket_insider_tracker.ingestor.archive.core_v2_audit import end_date_from_raw_market
from polymarket_insider_tracker.ingestor.archive.market_context_core import (
    PRIOR_PRINTS_LIMIT,
    PRIOR_PRINTS_LOOKBACK,
    PRIOR_PRINTS_ORDER_SQL,
    MarketContextCoreInputs,
    TapePricePrint,
    produce_market_context_core,
    stabilize_prior_prints,
)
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
      tf.feature_version,
      tf.payload,
      t.side,
      t.price,
      t.size_shares,
      t.notional_usdc,
      t.trade_ts,
      t.condition_id,
      t.token_id
    FROM trade_features tf
    JOIN trades t
      ON t.observation_id = tf.observation_id
     AND t.trade_ts = tf.trade_ts
    WHERE tf.payload -> 'core' IS NOT NULL
      AND tf.feature_version = :feature_version
      AND tf.order_as_of_contract = 'live_as_of'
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

_PRINTS_SELECT = text(
    f"""
    SELECT trade_ts, token_id, price, fill_fingerprint, observation_id
    FROM trades
    WHERE condition_id = :condition_id
      AND trade_ts >= :window_start
      AND trade_ts < :trade_ts
      AND fill_fingerprint IS NOT NULL
    ORDER BY {PRIOR_PRINTS_ORDER_SQL}
    LIMIT {PRIOR_PRINTS_LIMIT}
    """
)

_MARKET_SELECT = text("""
    SELECT question, info_knowability_regime, token_outcomes, raw_market_json
    FROM markets
    WHERE condition_id = :condition_id
      AND known_at <= :trade_ts
    ORDER BY known_at DESC
    LIMIT 1
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.i_am_using_disposable_db:
        return _fail("refusing: pass --i-am-using-disposable-db after confirming scratch Postgres")
    feature_version = args.feature_version or ArchiveSettings().feature_version
    report_feature_version(feature_version)
    pinned = mismatch_message(feature_version, expect=args.expect_feature_version)
    if pinned is not None:
        return _fail(pinned)
    if args.dry_run:
        return _run_dry()
    if not args.database_url:
        return _fail("DATABASE_URL / --database-url is required for live recompute")
    return _run_live(args.database_url, limit=args.limit, feature_version=feature_version)


def _run_dry() -> int:
    report = _synthetic_edge_report()
    mismatch_n = len(report["mismatches"])
    print(f"dry_run ok cases={report['case_count']} mismatches={mismatch_n}")
    return 0 if mismatch_n == 0 else 1


def _run_live(database_url: str, *, limit: int, feature_version: str) -> int:
    try:
        url = normalize_database_url(database_url)
    except Exception as exc:
        return _fail(str(exc))
    engine = create_engine(url)
    try:
        report = _live_report(
            engine,
            limit=limit,
            host_hint=_host_hint(database_url),
            feature_version=feature_version,
        )
    finally:
        engine.dispose()
    path = _write_receipt(report)
    print(
        f"wrote {path} feature_version={feature_version} "
        f"rows={report['row_count']} mismatches={len(report['mismatches'])}"
    )
    return 1 if report["mismatches"] else 0


def _synthetic_edge_report() -> dict[str, Any]:
    mismatches = _case_mismatches(_edge_cases(), produce_single_trade_core)
    mismatches.extend(
        _case_mismatches(_market_context_edge_cases(), produce_market_context_core)
    )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "dry_run",
        "case_count": len(_edge_cases()) + len(_market_context_edge_cases()),
        "mismatches": mismatches,
        "notes": [
            "secs_to_deadline uses trade-time markets endDate when present",
            "market-context: knowability/deadline/proposal + FP-once volumes/price_before",
        ],
    }


def _case_mismatches(
    cases: Sequence[Mapping[str, Any]], producer: Any
) -> list[dict[str, Any]]:
    mismatches: list[dict[str, Any]] = []
    for case in cases:
        result = producer(case["inputs"])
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
    return mismatches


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


def _market_context_edge_cases() -> list[dict[str, Any]]:
    ts = datetime(2026, 11, 30, 12, tzinfo=UTC)
    prints = stabilize_prior_prints(
        [
            TapePricePrint(ts - timedelta(minutes=30), "tok", Decimal("0.40"), "fp-a"),
            TapePricePrint(ts - timedelta(hours=2), "tok", Decimal("0.35"), "fp-b"),
            TapePricePrint(ts - timedelta(hours=30), "tok", Decimal("0.31"), "fp-c"),
        ]
    )
    return [
        {
            "name": "market_context_happy",
            "inputs": MarketContextCoreInputs(
                trade_ts=ts,
                trade_price=Decimal("0.42"),
                trade_token_id="tok",
                regime="private_edge_possible",
                question="Will it rain by noon?",
                end_date_present=True,
                raw_market_json={"umaResolutionStatuses": []},
                token_outcomes={"tok": {"outcome": "Yes"}},
                volume_notionals_1h_fp_once=[Decimal("10"), Decimal("5")],
                volume_notionals_24h_fp_once=[Decimal("10"), Decimal("5"), Decimal("20")],
                prior_prints_fp_once=prints,
            ),
            "expected_status": "ok",
            "expected_fields": {
                "could_outcome_be_knowable": True,
                "is_deadline_contract": True,
                "proposal_pending": False,
                "volume_1h_rebuilt": Decimal("15.000000"),
                "volume_24h_rebuilt": Decimal("35.000000"),
                "price_before_1m": Decimal("0.400000"),
                "price_before_1h": Decimal("0.350000"),
                "price_before_24h": Decimal("0.310000"),
                "price_drift_1h": Decimal("0.070000"),
            },
        }
    ]


def _live_report(
    engine: Engine, *, limit: int, host_hint: str, feature_version: str
) -> dict[str, Any]:
    rows = _load_feature_rows(engine, limit=limit, feature_version=feature_version)
    mismatches: list[dict[str, Any]] = []
    for row in rows:
        observed = _stored_core_fields(row["payload"])
        recomputed = _recompute_row(engine, row)
        diffs = compare_core_fields(recomputed.values, observed)
        status_obs = _stored_core_status(row["payload"])
        honesty_obs = _stored_field_status(row["payload"])
        honesty_diffs = compare_core_fields(recomputed.field_status, honesty_obs)
        if diffs or honesty_diffs or recomputed.status != status_obs:
            mismatches.append(
                {
                    "observation_id": row["observation_id"],
                    "order_as_of_contract": row["order_as_of_contract"],
                    "field_diffs": diffs,
                    "field_status_diffs": honesty_diffs,
                    "expected_status": recomputed.status,
                    "observed_status": status_obs,
                    "expected": stringify_core_fields(recomputed.values),
                    "observed": stringify_core_fields(observed),
                    "expected_field_status": dict(recomputed.field_status),
                    "observed_field_status": honesty_obs,
                }
            )
    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "mode": "live",
        "database_host_hint": host_hint,
        "feature_version": feature_version,
        "row_count": len(rows),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:50],
        "notes": [
            "secs_to_deadline from markets.raw_market_json endDate at known_at<=trade_ts",
            "denominators use fill_fingerprint match-once prior windows admitted tape",
            "market-context fields included under feature_version b.v3+",
            "field_status honesty reasons required under feature_version b.v4+",
            "scoped to feature_version so legacy rows are excluded",
        ],
    }


def _load_feature_rows(engine: Engine, *, limit: int, feature_version: str) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(
            _FEATURES_SELECT, {"limit_n": limit, "feature_version": feature_version}
        )
        return [dict(row._mapping) for row in result]


def _recompute_row(engine: Engine, row: Mapping[str, Any]) -> ProducerResult:
    notionals_24h = _window_notionals(
        engine,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
        hours=24,
    )
    notionals_1h = _window_notionals(
        engine,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
        hours=1,
    )
    volume = sum(notionals_24h, start=Decimal(0)) if notionals_24h else None
    market = _asof_market(
        engine,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
    )
    end_date = end_date_from_raw_market(None if market is None else market["raw_market_json"])
    side = str(row["side"] or "")
    core = produce_single_trade_core(
        SingleTradeCoreInputs(
            price=Decimal(str(row["price"])),
            size_shares=Decimal(str(row["size_shares"])),
            notional_usdc=Decimal(str(row["notional_usdc"])),
            exposure_increases=side.upper() == "BUY",
            trade_ts=row["trade_ts"],
            end_date=end_date,
            market_notionals_fp_once=notionals_24h,
            market_volume_fp_once=volume,
            wash_cleaned_denominator=False,
        )
    )
    market_context = _market_context_from_market(
        engine,
        row=row,
        market=market,
        notionals_1h=notionals_1h,
        notionals_24h=notionals_24h,
    )
    return combine_producer_results(core, market_context)


def _market_context_from_market(
    engine: Engine,
    *,
    row: Mapping[str, Any],
    market: Mapping[str, Any] | None,
    notionals_1h: list[Decimal],
    notionals_24h: list[Decimal],
) -> ProducerResult:
    prints, truncated = _prior_prints(
        engine,
        condition_id=str(row["condition_id"]),
        trade_ts=row["trade_ts"],
    )
    return produce_market_context_core(
        MarketContextCoreInputs(
            trade_ts=row["trade_ts"],
            trade_price=Decimal(str(row["price"])),
            trade_token_id=str(row["token_id"]),
            regime=None if market is None else market["info_knowability_regime"],
            question=None if market is None else market["question"],
            end_date_present=end_date_from_raw_market(
                None if market is None else market["raw_market_json"]
            )
            is not None,
            raw_market_json=None if market is None else market["raw_market_json"],
            token_outcomes=None if market is None else market["token_outcomes"],
            volume_notionals_1h_fp_once=notionals_1h,
            volume_notionals_24h_fp_once=notionals_24h,
            prior_prints_fp_once=prints,
            prior_prints_truncated=truncated,
        )
    )


def _asof_market(
    engine: Engine, *, condition_id: str, trade_ts: datetime
) -> dict[str, Any] | None:
    with engine.connect() as conn:
        row = conn.execute(
            _MARKET_SELECT, {"condition_id": condition_id, "trade_ts": trade_ts}
        ).mappings().first()
    return dict(row) if row is not None else None


def _window_notionals(
    engine: Engine, *, condition_id: str, trade_ts: datetime, hours: int
) -> list[Decimal]:
    window_start = trade_ts - timedelta(hours=hours)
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


def _prior_prints(
    engine: Engine, *, condition_id: str, trade_ts: datetime
) -> tuple[list[TapePricePrint], bool]:
    window_start = trade_ts - PRIOR_PRINTS_LOOKBACK
    with engine.connect() as conn:
        result = conn.execute(
            _PRINTS_SELECT,
            {
                "condition_id": condition_id,
                "window_start": window_start,
                "trade_ts": trade_ts,
            },
        )
        rows: list[TapePricePrint] = []
        for trade_ts_row, token_id, price, fingerprint, observation_id in result.all():
            if fingerprint is None or price is None or token_id is None:
                continue
            rows.append(
                TapePricePrint(
                    trade_ts=trade_ts_row,
                    token_id=str(token_id),
                    price=Decimal(str(price)),
                    fill_fingerprint=str(fingerprint),
                    observation_id=str(observation_id),
                )
            )
    truncated = len(rows) >= PRIOR_PRINTS_LIMIT
    return stabilize_prior_prints(rows), truncated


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


def _stored_field_status(payload: object) -> dict[str, str]:
    core = _core_object(payload)
    raw = core.get("field_status") if core else None
    if not isinstance(raw, dict):
        return {}
    return {str(key): str(value) for key, value in raw.items()}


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
    parser.add_argument(
        "--feature-version",
        default="",
        help="Defaults to ArchiveSettings / ARCHIVE_FEATURE_VERSION",
    )
    parser.add_argument(
        "--expect-feature-version",
        default="",
        help="Refuse unless resolved feature_version equals this pin",
    )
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
