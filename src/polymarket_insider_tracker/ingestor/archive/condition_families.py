"""Condition-id families that need different public metadata lookups."""

from __future__ import annotations

COMBO_CONDITION_PREFIX = "0x03"
SHORT_CONDITION_LENGTH = 64


def normalized_condition_id(condition_id: str) -> str:
    """Lowercase hex condition id without changing stored tape identity."""
    return condition_id.strip().lower()


def is_combo_condition_id(condition_id: str) -> bool:
    """True for 31-byte combo ids stored as 64-character ``0x03…`` values."""
    value = normalized_condition_id(condition_id)
    return len(value) == SHORT_CONDITION_LENGTH and value.startswith(COMBO_CONDITION_PREFIX)


def is_truncated_ordinary_condition_id(condition_id: str) -> bool:
    """True for ordinary CTF ids missing the trailing byte, stored as 64 chars."""
    value = normalized_condition_id(condition_id)
    if len(value) != SHORT_CONDITION_LENGTH:
        return False
    return not is_combo_condition_id(value)
