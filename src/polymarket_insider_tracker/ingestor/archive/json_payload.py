"""Narrow stored JSON values to string-keyed objects and arrays."""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

__all__ = ["json_array", "json_object"]


def json_object(value: object) -> dict[str, object] | None:
    """Return ``value`` as a string-keyed object, or ``None`` when it is not one."""
    if not isinstance(value, Mapping):
        return None
    mapping = cast(Mapping[object, object], value)
    narrowed: dict[str, object] = {}
    for raw_key, raw_item in mapping.items():
        key: object = raw_key
        item: object = raw_item
        if not isinstance(key, str):
            return None
        narrowed[key] = item
    return narrowed


def json_array(value: object) -> list[object] | None:
    """Return ``value`` as a list, or ``None`` when it is not a JSON array."""
    if not isinstance(value, list):
        return None
    items: list[object] = []
    for raw_item in cast(list[object], value):
        item: object = raw_item
        items.append(item)
    return items
