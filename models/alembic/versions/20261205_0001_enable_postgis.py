"""Enable PostGIS.

PostGIS is installed in the db image, but a database only gets it once the extension is
created in it. Layers' data tables, created at run time, need it for their geom column.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def downgrade() -> None:
    # Fails while any data table still has a geometry column, which is what we want.
    op.execute("DROP EXTENSION IF EXISTS postgis")
