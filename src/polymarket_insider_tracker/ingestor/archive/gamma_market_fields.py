"""Extract durable market fields from Gamma market JSON."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.json_payload import json_array, json_object

__all__ = ["gamma_neg_risk", "gamma_series_slug"]


def gamma_neg_risk(raw: object | None) -> bool | None:
    """Gamma ``negRisk`` when present as a boolean; combo payloads omit it."""
    mapping = json_object(raw)
    value = None if mapping is None else mapping.get("negRisk")
    return value if isinstance(value, bool) else None


def gamma_series_slug(raw: object | None) -> str | None:
    """Resolve series slug from top-level or nested ``events[0]`` Gamma fields."""
    mapping = json_object(raw)
    if mapping is None:
        return None
    top = _text(mapping.get("seriesSlug")) or _text(mapping.get("series_slug"))
    if top is not None:
        return top
    return _series_from_events(mapping.get("events"))


def _series_from_events(events: object) -> str | None:
    items = json_array(events)
    if items is None or not items:
        return None
    first = json_object(items[0])
    if first is None:
        return None
    nested = _text(first.get("seriesSlug")) or _text(first.get("series_slug"))
    if nested is not None:
        return nested
    return _series_list_slug(first.get("series"))


def _series_list_slug(series: object) -> str | None:
    items = json_array(series)
    if items is None or not items:
        return None
    entry = json_object(items[0])
    if entry is None:
        return None
    return _text(entry.get("slug"))


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
