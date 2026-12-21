#!/usr/bin/env python3
"""Export a dual-stratum signed-flow evidence pack from a disposable cohort.

Never burn-in: requires ``--i-am-using-disposable-db``. Optional ``--decode-receipts``
re-reads OrderFilled maker/taker on scratch RPC. Writes JSON under
``specs/013-signed-flow-honesty/evidence/``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from polymarket_insider_tracker.ingestor.archive.receipt_decode import (
    build_http_receipt_fetcher,
    decode_receipt_for_trade,
)
from polymarket_insider_tracker.ingestor.archive.signed_flow_evidence import (
    SignedFlowEvidencePack,
    SignedFlowFill,
    build_signed_flow_evidence_pack,
)
from polymarket_insider_tracker.storage.database_url import normalize_database_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = (
    REPOSITORY_ROOT
    / "specs"
    / "013-signed-flow-honesty"
    / "evidence"
    / "signed-flow-evidence-latest.json"
)

_UPDATE_ROLES = text("""
    UPDATE trades
    SET maker_wallet = :maker_wallet,
        taker_wallet = :taker_wallet
    WHERE trade_ts = :trade_ts
      AND observation_id = :observation_id
    """)

_SELECT = text("""
    SELECT
      observation_id,
      transaction_hash,
      token_id,
      proxy_wallet,
      side,
      receipt_status,
      onchain_direction,
      log_index,
      fill_fingerprint,
      trade_ts,
      block_number,
      maker_wallet,
      taker_wallet,
      price,
      size_shares
    FROM trades
    WHERE receipt_status IN ('ok', 'partial')
    ORDER BY trade_ts DESC
    LIMIT :limit_n
    """)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    error = _cli_error(args)
    if error is not None:
        return _fail(error)
    try:
        engine_url = normalize_database_url(args.database_url or os.environ.get("DATABASE_URL", ""))
    except Exception as exc:
        return _fail(str(exc))
    fills = asyncio.run(
        _fills_from_rows(
            _load_engine_rows(engine_url, limit=args.limit),
            decode=args.decode_receipts,
            rpc_url=args.rpc_url,
        )
    )
    if args.decode_receipts:
        _persist_decoded_roles(engine_url, fills)
    pack = build_signed_flow_evidence_pack(
        fills,
        feature_version=args.feature_version,
        proof_cohort_id=args.proof_cohort_id,
    )
    _write_pack(args, fills, pack)
    print(json.dumps({"wrote": str(args.output), "classifiable_n": pack.classifiable_n}))
    return 0


def _cli_error(args: argparse.Namespace) -> str | None:
    if not args.i_am_using_disposable_db:
        return "refusing: pass --i-am-using-disposable-db after confirming scratch Postgres"
    if not (args.database_url or os.environ.get("DATABASE_URL", "")):
        return "DATABASE_URL / --database-url is required"
    if args.decode_receipts and not args.rpc_url:
        return "POLYGON_RPC_URL / --rpc-url required when --decode-receipts is set"
    return None


def _load_engine_rows(engine_url: str, *, limit: int) -> list[Mapping[str, Any]]:
    engine = create_engine(engine_url)
    try:
        return _load_rows(engine, limit=limit)
    finally:
        engine.dispose()


def _write_pack(
    args: argparse.Namespace, fills: Sequence[SignedFlowFill], pack: SignedFlowEvidencePack
) -> None:
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "proof_cohort_id": args.proof_cohort_id,
        "feature_version": args.feature_version,
        "row_count": len(fills),
        "decoded_receipts": bool(args.decode_receipts),
        "pack": pack.to_dict(),
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_rows(engine: Engine, *, limit: int) -> list[Mapping[str, Any]]:
    with engine.connect() as conn:
        result = conn.execute(_SELECT, {"limit_n": limit})
        return [dict(row) for row in result.mappings()]


async def _fills_from_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    decode: bool,
    rpc_url: str,
) -> list[SignedFlowFill]:
    decoded = await _decode_map(rows, decode=decode, rpc_url=rpc_url)
    fills: list[SignedFlowFill] = []
    for row in rows:
        obs = str(row["observation_id"])
        maker_taker = decoded.get(obs, (None, None))
        fills.append(_fill_from_row(row, maker=maker_taker[0], taker=maker_taker[1]))
    return fills


async def _decode_map(
    rows: Sequence[Mapping[str, Any]],
    *,
    decode: bool,
    rpc_url: str,
) -> dict[str, tuple[str | None, str | None]]:
    if not decode:
        return {}
    fetcher = build_http_receipt_fetcher(rpc_url)
    out: dict[str, tuple[str | None, str | None]] = {}
    for row in rows:
        out[str(row["observation_id"])] = await _decode_one(fetcher, row)
    return out


async def _decode_one(fetcher: Any, row: Mapping[str, Any]) -> tuple[str | None, str | None]:
    receipt = await fetcher(str(row["transaction_hash"]))
    if receipt is None:
        return None, None
    fill = decode_receipt_for_trade(
        receipt,
        proxy_wallet=str(row["proxy_wallet"]),
        token_id=str(row["token_id"]),
    )
    return fill.maker, fill.taker


def _fill_from_row(
    row: Mapping[str, Any], *, maker: str | None, taker: str | None
) -> SignedFlowFill:
    strength = "strong" if row.get("log_index") is not None else "weak"
    fingerprint = row.get("fill_fingerprint")
    return SignedFlowFill(
        observation_id=str(row["observation_id"]),
        proxy_wallet=str(row["proxy_wallet"]),
        side=str(row["side"]),
        receipt_status=str(row["receipt_status"]),
        onchain_direction=_optional_str(row.get("onchain_direction")),
        fill_fingerprint=_optional_str(fingerprint),
        fingerprint_strength=strength,
        maker=maker or _optional_str(row.get("maker_wallet")),
        taker=taker or _optional_str(row.get("taker_wallet")),
        trade_ts=row["trade_ts"],
        block_number=_optional_int(row.get("block_number")),
        log_index=_optional_int(row.get("log_index")),
        transaction_hash=str(row.get("transaction_hash") or ""),
        token_id=str(row.get("token_id") or ""),
        price=_optional_decimal(row.get("price")),
        size_shares=_optional_decimal(row.get("size_shares")),
    )


def _persist_decoded_roles(engine_url: str, fills: Sequence[SignedFlowFill]) -> None:
    engine = create_engine(engine_url)
    try:
        with engine.begin() as conn:
            for fill in fills:
                _persist_one_role(conn, fill)
    finally:
        engine.dispose()


def _persist_one_role(conn: Connection, fill: SignedFlowFill) -> None:
    if fill.maker is None and fill.taker is None:
        return
    conn.execute(
        _UPDATE_ROLES,
        {
            "maker_wallet": fill.maker,
            "taker_wallet": fill.taker,
            "observation_id": fill.observation_id,
            "trade_ts": fill.trade_ts,
        },
    )


def _optional_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return int(str(value))


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text_value = str(value)
    return text_value if text_value else None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--limit", type=int, default=100_000)
    parser.add_argument(
        "--feature-version",
        default=os.environ.get("ARCHIVE_FEATURE_VERSION", "b.v22"),
    )
    parser.add_argument("--proof-cohort-id", default="featuring_audit_scratch")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--decode-receipts", action="store_true")
    parser.add_argument("--rpc-url", default=os.environ.get("POLYGON_RPC_URL", ""))
    parser.add_argument("--i-am-using-disposable-db", action="store_true")
    return parser


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
