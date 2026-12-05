"""Add layer_sources; a layer no longer holds its own CSV settings.

A layer now says only what it is (its columns, geometry type and style). Its data comes
from any number of rows in layer_sources, each one CSV file with its own mapping.

Data tables made before this have no source_id column, so this migration refuses to run
while any layer exists. Delete them first (`make delete-layer layer=<name>`) and add them
again afterwards.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_SETTINGS = ("csv", "geometry", "longitude", "latitude", "metric", "mapping", "loaded_at")


def require_no_layers() -> None:
    if op.get_bind().execute(sa.text("SELECT count(*) FROM layers")).scalar():
        raise RuntimeError(
            "This migration needs an empty layers table. Delete each layer first "
            "(make delete-layer layer=<name>), then add them again afterwards."
        )


def upgrade() -> None:
    require_no_layers()

    op.create_table(
        "layer_sources",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("layer", sa.Text(), nullable=False),
        sa.Column("csv", sa.Text(), nullable=False),
        sa.Column("geometry", sa.Text(), nullable=True),
        sa.Column("longitude", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Text(), nullable=True),
        sa.Column("metric", sa.Text(), nullable=True),
        sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["layer"], ["layers.name"], name="fk_layer_sources_layer_layers", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_layer_sources"),
    )
    op.create_index("ix_layer_sources_layer", "layer_sources", ["layer"])

    for column in SOURCE_SETTINGS:
        op.drop_column("layers", column)
    op.add_column(
        "layers", sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False)
    )
    op.alter_column("layers", "title_column", nullable=True, server_default=None)


def downgrade() -> None:
    require_no_layers()

    op.alter_column("layers", "title_column", nullable=False, server_default="name")
    op.drop_column("layers", "columns")
    op.add_column("layers", sa.Column("csv", sa.Text(), nullable=False))
    op.add_column("layers", sa.Column("geometry", sa.Text(), nullable=True))
    op.add_column("layers", sa.Column("longitude", sa.Text(), nullable=True))
    op.add_column("layers", sa.Column("latitude", sa.Text(), nullable=True))
    op.add_column("layers", sa.Column("metric", sa.Text(), nullable=True))
    op.add_column(
        "layers", sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False)
    )
    op.add_column("layers", sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=True))

    op.drop_index("ix_layer_sources_layer", table_name="layer_sources")
    op.drop_table("layer_sources")
