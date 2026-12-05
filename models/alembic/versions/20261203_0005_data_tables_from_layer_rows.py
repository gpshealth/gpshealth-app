"""Data tables are built from layer rows.

A layer's row now fully describes its data table, which the pipelines create. The row
gains a geometry type, a WKT column setting and a metric column setting, and `columns` is
renamed `mapping`.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("layers", "columns", new_column_name="mapping")
    op.alter_column("layers", "longitude", nullable=True)
    op.alter_column("layers", "latitude", nullable=True)
    op.add_column(
        "layers", sa.Column("geometry_type", sa.Text(), server_default="point", nullable=False)
    )
    op.add_column("layers", sa.Column("geometry", sa.Text(), nullable=True))
    op.add_column("layers", sa.Column("metric", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("layers", "metric")
    op.drop_column("layers", "geometry")
    op.drop_column("layers", "geometry_type")
    op.alter_column("layers", "latitude", nullable=False)
    op.alter_column("layers", "longitude", nullable=False)
    op.alter_column("layers", "mapping", new_column_name="columns")
