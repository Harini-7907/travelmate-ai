"""Add finalized_at column to trips table

Revision ID: 0003_add_trip_finalized_at
Revises: 0002_add_trip_name
Create Date: 2026-11-19 14:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_add_trip_finalized_at"
down_revision: Union[str, None] = "0002_add_trip_name"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "trips",
        sa.Column(
            "finalized_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("trips", "finalized_at")
