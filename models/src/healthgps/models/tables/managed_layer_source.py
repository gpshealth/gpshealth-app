"""The `managed_layer_sources` table: the files a layer's data comes from.

A layer has any number of sources. Each is one CSV file, with its own account of which
of its columns fill the layer's data table. The pipelines load them one at a time.
"""

from datetime import datetime

from healthgps.models.tables.base import Base
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class ManagedLayerSource(Base):
    """One CSV file loaded into a layer's data table. Rows in the data table carry this
    row's id as their source_id."""

    __tablename__ = "managed_layer_sources"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    layer: Mapped[str] = mapped_column(
        Text, ForeignKey("managed_layers.name", ondelete="CASCADE"), index=True
    )

    # The file, in ./data, and which of its columns to use.
    csv: Mapped[str] = mapped_column(Text)
    # The CSV column(s) holding each row's shape: either one column of WKT text in
    # longitude/latitude coordinates, or (point layers only) a longitude and a latitude column.
    geometry: Mapped[str | None] = mapped_column(Text)
    longitude: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[str | None] = mapped_column(Text)
    # The CSV column holding each row's score, a number (optional).
    metric: Mapped[str | None] = mapped_column(Text)
    # Layer column -> CSV column. A layer column left out stays empty for this source.
    mapping: Mapped[dict[str, str]] = mapped_column(JSONB)

    # Written by the pipelines. status is "pending" until the file is loaded, then
    # "ready", or "failed: ..." with the reason.
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    row_count: Mapped[int | None] = mapped_column(Integer)
    loaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
