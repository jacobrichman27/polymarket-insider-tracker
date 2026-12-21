"""Persist OrderFilled maker/taker wallets for signed-flow convention.

Revision ID: 010_receipt_maker_taker
Revises: 009_knowability_confidence
Create Date: 2026-12-19 00:00:00.000000+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010_receipt_maker_taker"
down_revision: str | None = "009_knowability_confidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

__all__ = [
    "branch_labels",
    "depends_on",
    "down_revision",
    "downgrade",
    "revision",
    "upgrade",
]


def upgrade() -> None:
    op.add_column("trades", sa.Column("maker_wallet", sa.Text(), nullable=True))
    op.add_column("trades", sa.Column("taker_wallet", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("trades", "taker_wallet")
    op.drop_column("trades", "maker_wallet")
