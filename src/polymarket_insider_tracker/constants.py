"""Dependency-free constants shared across storage, ingestor, and detector layers.

Every subpackage is expected to be able to import this module without pulling
in any other part of the package, so it must never gain imports.
"""

from __future__ import annotations

UNRECORDED_DELIVERY_DISPOSITION = "unrecorded"

REGIME_PRIVATE_EDGE = "private_edge_possible"
REGIME_PRIVATE_SETTLEMENT_LEGACY = "private_settlement_possible"
REGIME_PRIVATE_FACTOR_LEGACY = "private_factor_possible"
REGIME_UNKNOWN = "unknown"
REGIME_NO_PRIVATE_EDGE = "no_private_edge"

VALID_KNOWABILITY_REGIMES = frozenset(
    {
        REGIME_NO_PRIVATE_EDGE,
        REGIME_PRIVATE_EDGE,
        REGIME_UNKNOWN,
    }
)

LABEL_SOURCE_UNKNOWN = "unknown"

ORDER_AS_OF_LIVE = "live_as_of"
ORDER_AS_OF_FULLY_ENRICHED = "fully_enriched"

RECEIPT_VALUE_OK = frozenset({"ok", "partial"})

__all__ = [
    "LABEL_SOURCE_UNKNOWN",
    "ORDER_AS_OF_FULLY_ENRICHED",
    "ORDER_AS_OF_LIVE",
    "RECEIPT_VALUE_OK",
    "REGIME_NO_PRIVATE_EDGE",
    "REGIME_PRIVATE_EDGE",
    "REGIME_PRIVATE_FACTOR_LEGACY",
    "REGIME_PRIVATE_SETTLEMENT_LEGACY",
    "REGIME_UNKNOWN",
    "UNRECORDED_DELIVERY_DISPOSITION",
    "VALID_KNOWABILITY_REGIMES",
]
