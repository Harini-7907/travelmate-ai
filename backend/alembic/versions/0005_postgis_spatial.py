"""Add PostGIS SRID 4326 Point coordinates column and GiST spatial index to venue_metadata

Revision ID: 0005_postgis_spatial
Revises: 0004_core_schema_parity
Create Date: 2026-12-01 09:35:00

Notes:
- Additive-only PostGIS spatial migration for venue_metadata.
- Uses GeoAlchemy2 Geometry(geometry_type='POINT', srid=4326, spatial_index=False) on PostgreSQL
  with an explicit deterministic GiST expression index on (coordinates::geography) to accelerate
  meter-based ST_DWithin(coordinates::geography, ..., :radius_meters) queries.
- Preserves existing lat, lng, and 384-dimensional JSON embedding columns.
- Safely falls back to nullable Text on SQLite so local SQLite test suites remain compatible.
- Downgrade removes ONLY objects introduced by revision 0005 (never drops the postgis extension).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0005_postgis_spatial"
down_revision: Union[str, None] = "0004_core_schema_parity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SPATIAL_INDEX_NAME = "idx_venue_metadata_coordinates_geog_gist"


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "postgresql"

    if dialect_name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        op.add_column(
            "venue_metadata",
            sa.Column(
                "coordinates",
                Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
                nullable=True,
            ),
        )
        op.execute(
            f"CREATE INDEX {SPATIAL_INDEX_NAME} "
            "ON venue_metadata USING GIST ((coordinates::geography))"
        )
    else:
        op.add_column(
            "venue_metadata",
            sa.Column("coordinates", sa.Text(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "postgresql"

    if dialect_name == "postgresql":
        op.execute(f"DROP INDEX IF EXISTS {SPATIAL_INDEX_NAME}")
        op.drop_column("venue_metadata", "coordinates")
    else:
        with op.batch_alter_table("venue_metadata") as batch_op:
            batch_op.drop_column("coordinates")
