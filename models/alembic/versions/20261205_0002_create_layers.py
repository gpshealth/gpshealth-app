"""Create the layers table: what each map layer is and how it is drawn.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "layers",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_public", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("geometry_type", sa.Text(), server_default="point", nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("title_column", sa.Text(), nullable=True),
        sa.Column("description_column", sa.Text(), nullable=True),
        sa.Column("shape", sa.Text(), server_default="circle", nullable=False),
        sa.Column("color", sa.Text(), server_default="#1f77b4", nullable=False),
        sa.Column("size", sa.Integer(), server_default="7", nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("name", name="pk_layers"),
    )


def downgrade() -> None:
    op.drop_table("layers")
