"""Funding route vocabulary for Core funding_route (CV-021 / T050)."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.json_payload import json_object

__all__ = ["ROUTE_DIRECT", "ROUTE_ROUTER_OR_DEPOSIT", "is_routed_funding"]

ROUTE_DIRECT = "direct"
ROUTE_ROUTER_OR_DEPOSIT = "router_or_deposit"


def is_routed_funding(payload: object | None) -> bool:
    """True when the first deposit came through a bridge or deposit service."""
    mapping = json_object(payload)
    return mapping is not None and mapping.get("funding_route") == ROUTE_ROUTER_OR_DEPOSIT
