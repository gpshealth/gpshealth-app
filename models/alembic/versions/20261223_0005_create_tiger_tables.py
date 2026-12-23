"""Create the tiger_states and tiger_counties tables: TIGER/Line boundaries, by year.

Background tables, filled by the worker's load_tiger_* tasks.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _geom() -> sa.Column:
    return sa.Column(
        "geom",
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
        nullable=False,
    )


def upgrade() -> None:
    op.create_geospatial_table(
        "tiger_states",
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("geoid", sa.Text(), nullable=False),
        sa.Column("statefp", sa.Text(), nullable=False),
        sa.Column("stusps", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), nullable=False),
        sa.Column("division", sa.Text(), nullable=False),
        sa.Column("aland", sa.BigInteger(), nullable=False),
        sa.Column("awater", sa.BigInteger(), nullable=False),
        _geom(),
        sa.PrimaryKeyConstraint("year", "geoid", name="pk_tiger_states"),
    )
    op.create_geospatial_index(
        "ix_tiger_states_geom", "tiger_states", ["geom"], postgresql_using="gist"
    )

    op.create_geospatial_table(
        "tiger_counties",
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("geoid", sa.Text(), nullable=False),
        sa.Column("statefp", sa.Text(), nullable=False),
        sa.Column("countyfp", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("namelsad", sa.Text(), nullable=False),
        sa.Column("aland", sa.BigInteger(), nullable=False),
        sa.Column("awater", sa.BigInteger(), nullable=False),
        _geom(),
        sa.PrimaryKeyConstraint("year", "geoid", name="pk_tiger_counties"),
    )
    op.create_geospatial_index(
        "ix_tiger_counties_geom", "tiger_counties", ["geom"], postgresql_using="gist"
    )
    op.create_index("ix_tiger_counties_statefp", "tiger_counties", ["statefp"])


def downgrade() -> None:
    op.drop_index("ix_tiger_counties_statefp", table_name="tiger_counties")
    op.drop_geospatial_index(
        "ix_tiger_counties_geom",
        table_name="tiger_counties",
        postgresql_using="gist",
        column_name="geom",
    )
    op.drop_geospatial_table("tiger_counties")
    op.drop_geospatial_index(
        "ix_tiger_states_geom",
        table_name="tiger_states",
        postgresql_using="gist",
        column_name="geom",
    )
    op.drop_geospatial_table("tiger_states")
