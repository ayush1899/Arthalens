"""Persist one cross-asset forecast report per day and data mode.

Revision ID: c51d2e7a9b43
Revises: 3a54b851a17b
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c51d2e7a9b43"
down_revision: str | None = "3a54b851a17b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daily_market_report_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("data_mode", sa.String(length=16), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daily_market_report_snapshots")),
        sa.UniqueConstraint("report_date", "data_mode", name="uq_daily_market_report_date_mode"),
    )


def downgrade() -> None:
    op.drop_table("daily_market_report_snapshots")
