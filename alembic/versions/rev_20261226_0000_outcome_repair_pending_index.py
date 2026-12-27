"""Index pending outcome-repair rows by observed_at.

Revision ID: 012_outcome_repair_pending_index
Revises: 011_dune_identity_sync_runs
Create Date: 2026-12-26 00:00:00.000000+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "012_outcome_repair_pending_index"
down_revision: str | None = "011_dune_identity_sync_runs"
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
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_trades_repair_pending_observed
        ON trades (observed_at)
        WHERE outcome_repair_status = 'not_attempted'
        """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_trades_repair_pending_observed")
