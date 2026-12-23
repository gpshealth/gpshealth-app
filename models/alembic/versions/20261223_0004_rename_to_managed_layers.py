"""Rename layers to managed_layers and layer_sources to managed_layer_sources.

The rows are kept. The key, index, foreign key and id sequence are renamed with their
tables, so their names still follow the naming convention in tables/base.py.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(old_layers: str, new_layers: str, old_sources: str, new_sources: str) -> None:
    op.rename_table(old_layers, new_layers)
    op.rename_table(old_sources, new_sources)
    op.execute(f"ALTER INDEX pk_{old_layers} RENAME TO pk_{new_layers}")
    op.execute(f"ALTER INDEX pk_{old_sources} RENAME TO pk_{new_sources}")
    op.execute(f"ALTER INDEX ix_{old_sources}_layer RENAME TO ix_{new_sources}_layer")
    op.execute(
        f"ALTER TABLE {new_sources} RENAME CONSTRAINT fk_{old_sources}_layer_{old_layers} "
        f"TO fk_{new_sources}_layer_{new_layers}"
    )
    op.execute(f"ALTER SEQUENCE {old_sources}_id_seq RENAME TO {new_sources}_id_seq")


def upgrade() -> None:
    _rename("layers", "managed_layers", "layer_sources", "managed_layer_sources")


def downgrade() -> None:
    _rename("managed_layers", "layers", "managed_layer_sources", "layer_sources")
