"""Add title_column and description_column to layers.

They name the data-table columns used as a clicked feature's title and description.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "layers", sa.Column("title_column", sa.Text(), server_default="name", nullable=False)
    )
    op.add_column("layers", sa.Column("description_column", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("layers", "description_column")
    op.drop_column("layers", "title_column")
