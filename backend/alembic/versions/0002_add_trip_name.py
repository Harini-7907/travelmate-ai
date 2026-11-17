"""Add name column to trips table

Revision ID: 0002_add_trip_name
Revises: 0001_initial_schema
Create Date: 2026-11-17 19:22:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_trip_name"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "trips",
        sa.Column(
            "name",
            sa.String(length=160),
            nullable=False,
            server_default="Group Trip",
        ),
    )


def downgrade() -> None:
    op.drop_column("trips", "name")
