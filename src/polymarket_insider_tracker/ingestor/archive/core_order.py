"""Admitted-tape total order for Core derived fields.

Order key: ``(trade_ts, block_number ASC NULLS LAST, log_index ASC NULLS LAST,
observation_id)``. Missing locators sort after present ones. Aligns with Data.md
Collection ordering for same-timestamp legs.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypeVar

__all__ = [
    "TapeOrderLeg",
    "TapeOrdered",
    "sorted_by_tape_order",
    "tape_order_key",
]


class TapeOrdered(Protocol):
    @property
    def trade_ts(self) -> datetime: ...

    @property
    def observation_id(self) -> str: ...

    @property
    def block_number(self) -> int | None: ...

    @property
    def log_index(self) -> int | None: ...


T = TypeVar("T", bound=TapeOrdered)


@dataclass(frozen=True)
class TapeOrderLeg:
    """Minimal locator fields for admitted-tape ordering."""

    trade_ts: datetime
    observation_id: str
    block_number: int | None = None
    log_index: int | None = None


def tape_order_key(leg: TapeOrdered) -> tuple[object, ...]:
    """``(trade_ts, block, log, observation_id)``; missing locators sort after present."""
    return (
        leg.trade_ts,
        leg.block_number is None,
        0 if leg.block_number is None else leg.block_number,
        leg.log_index is None,
        0 if leg.log_index is None else leg.log_index,
        leg.observation_id,
    )


def sorted_by_tape_order(legs: Sequence[T]) -> list[T]:
    return sorted(legs, key=tape_order_key)
