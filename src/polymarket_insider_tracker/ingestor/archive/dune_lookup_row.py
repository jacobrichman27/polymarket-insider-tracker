"""Normalize one Dune users_address_lookup_v2 row."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from polymarket_insider_tracker.ingestor.archive.evm_ids import (
    checksum_evm_address,
    normalize_tx_hash,
)
from polymarket_insider_tracker.ingestor.archive.json_payload import json_object

__all__ = [
    "DUNE_EXACTNESS_REASON",
    "DUNE_TABLE",
    "DUNE_WRITER",
    "DUNE_WRITER_SCHEMA",
    "DuneLookupRow",
    "curated_external_first_fund",
    "parse_dune_lookup_row",
]

DUNE_TABLE = "polymarket_polygon.users_address_lookup_v2"
DUNE_WRITER = "dune"
DUNE_WRITER_SCHEMA = "dune_users_address_lookup_v2"
DUNE_EXACTNESS_REASON = "dune_curated_first_fund"


@dataclass(frozen=True)
class DuneLookupRow:
    """One curated Polymarket wallet identity and first-funding fact."""

    proxy_wallet: str
    owner_address: str | None
    wallet_type: str | None
    wallet_created_at: datetime | None
    first_funder: str | None
    first_funded_at: datetime | None
    first_funded_tx_hash: str | None
    has_been_funded: bool | None
    protocol_first_funder: str | None


def parse_dune_lookup_row(raw: object) -> DuneLookupRow | None:
    """Return a normalized lookup row, or None when the proxy address is unusable."""
    mapping = json_object(raw)
    if mapping is None:
        return None
    proxy = _address(mapping.get("polymarket_wallet"))
    if proxy is None:
        return None
    first_funder, protocol = _external_or_protocol(mapping.get("first_funded_by"))
    return DuneLookupRow(
        proxy_wallet=proxy,
        owner_address=_address(mapping.get("owner")),
        wallet_type=_wallet_type(mapping.get("wallet_type")),
        wallet_created_at=_timestamp(mapping.get("created_time")),
        first_funder=first_funder,
        first_funded_at=_timestamp(mapping.get("first_funded_time")),
        first_funded_tx_hash=normalize_tx_hash(mapping.get("first_funded_tx_hash")),
        has_been_funded=_bool(mapping.get("has_been_funded")),
        protocol_first_funder=protocol,
    )


def curated_external_first_fund(row: DuneLookupRow) -> bool:
    """True when Dune names an external first funder and a first-fund clock."""
    if row.has_been_funded is False:
        return False
    return row.first_funder is not None and row.first_funded_at is not None


def _external_or_protocol(raw: object) -> tuple[str | None, str | None]:
    address = _address(raw)
    if address is None:
        return None, None
    from polymarket_insider_tracker.ingestor.archive.funding_transfer import (
        POLYMARKET_PROTOCOL_CONTRACTS,
    )

    if address.lower() in POLYMARKET_PROTOCOL_CONTRACTS:
        return None, address
    return address, None


def _address(raw: object) -> str | None:
    checksum = checksum_evm_address(_hex_address(raw))
    if checksum is None:
        return None
    return str(checksum).lower()


def _hex_address(raw: object) -> object:
    if isinstance(raw, bytes):
        return "0x" + raw.hex()
    if not isinstance(raw, str):
        return raw
    text = raw.strip()
    if text.startswith(("0x", "0X")):
        return text
    if text.startswith(("\\x", "\\X")):
        return "0x" + text[2:]
    if len(text) == 40:
        return "0x" + text
    return text


def _wallet_type(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    return text or None


def _timestamp(raw: object) -> datetime | None:
    if isinstance(raw, datetime):
        return _aware(raw)
    parsed = _parse_timestamp(raw)
    return None if parsed is None else _aware(parsed)


def _parse_timestamp(raw: object) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _bool(raw: object) -> bool | None:
    if isinstance(raw, bool):
        return raw
    return None
