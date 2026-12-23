"""The `managed_layers` table: what each managed map layer is and how it is drawn.

A layer's data comes from its sources (`managed_layer_source.py`), and is held in a data table
built from the layer's row by `generate_layer_table` in `../layer.py`. A layer and its
data table share a name (for example `efos`).
"""

from datetime import datetime

from healthgps.models.tables.base import Base
from sqlalchemy import Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class ManagedLayer(Base):
    """One map layer. Admins manage these rows; the pipelines write back the status
    columns at the bottom."""

    __tablename__ = "managed_layers"

    # Also the name of the data table and of the GeoServer layer.
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Public layers are open to everyone. Private layers need a signed-in user.
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="true")

    # What the data table holds: point, line or polygon shapes, and these text columns.
    # Both are fixed when the layer is created; every source fills the same columns.
    geometry_type: Mapped[str] = mapped_column(Text, server_default="point")
    columns: Mapped[list[str]] = mapped_column(JSONB)

    # Which of those columns describe a feature when it is clicked.
    title_column: Mapped[str | None] = mapped_column(Text)
    description_column: Mapped[str | None] = mapped_column(Text)

    # How features are drawn. shape is for points; size is a point's size or a line's width.
    shape: Mapped[str] = mapped_column(Text, server_default="circle")
    color: Mapped[str] = mapped_column(Text, server_default="#1f77b4")
    size: Mapped[int] = mapped_column(Integer, server_default="7")

    # Written by the pipelines. status is "pending" until the layer is first published,
    # then "ready", or "failed: ..." with the reason. row_count is the total over all sources.
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    row_count: Mapped[int | None] = mapped_column(Integer)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
