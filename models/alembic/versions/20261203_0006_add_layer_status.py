"""Add status to layers.

The pipelines write how a layer's last load or publish ended: `ready`, or `failed: ...`
with the reason. A layer that has not been processed yet is `pending`.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "layers", sa.Column("status", sa.Text(), server_default="pending", nullable=False)
    )
    op.execute("UPDATE layers SET status = 'ready' WHERE published_at IS NOT NULL")


def downgrade() -> None:
    op.drop_column("layers", "status")
