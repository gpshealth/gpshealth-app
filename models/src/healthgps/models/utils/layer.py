"""A layer's data table, built from the layer's row in the `managed_layers` table.

Data tables are not SQLAlchemy models and Alembic does not manage them. The pipelines
create a layer's table when the layer is added, and fill it from the layer's sources.
"""

import re

from geoalchemy2 import Geometry
from healthgps.models.tables import ManagedLayer, ManagedLayerSource
from healthgps.models.tables.base import NAMING_CONVENTION, Base
from sqlalchemy import BigInteger, Column, Double, Identity, Index, MetaData, Table, Text

# managed_layers.geometry_type -> the PostGIS type of the data table's geom column. Lines and
# polygons are stored in their multi- form, so one file may mix single and multi shapes.
GEOMETRY_TYPES = {"point": "POINT", "line": "MULTILINESTRING", "polygon": "MULTIPOLYGON"}

# Columns every data table has; a layer's own columns may not use these names.
FIXED_COLUMNS = ("id", "source_id", "metric", "geom")

# Layer names and column names become table and column names in SQL.
PLAIN_NAME = re.compile(r"[a-z][a-z0-9_]{0,49}")
# Tables in the same database that a layer's data table must never be mistaken for.
OTHER_TABLES = ("alembic_version", "spatial_ref_sys")


def check_layer_names(layer: ManagedLayer) -> None:
    """Raise ValueError unless the layer's name and its column names are safe to use as
    a table name and column names."""
    for name in [layer.name, *layer.columns]:
        if not PLAIN_NAME.fullmatch(name):
            raise ValueError(
                f"layer {layer.name}: {name!r} must start with a lowercase letter and use "
                "only lowercase letters, digits and underscores (50 at most)"
            )
    taken = sorted(set(layer.columns) & set(FIXED_COLUMNS))
    if taken:
        raise ValueError(f"layer {layer.name}: columns may not use the name(s) {taken}")
    if len(set(layer.columns)) != len(layer.columns):
        raise ValueError(f"layer {layer.name}: a column is named twice")
    if (
        layer.name in Base.metadata.tables
        or layer.name in OTHER_TABLES
        or layer.name.startswith("procrastinate_")
    ):
        raise ValueError(f"layer {layer.name}: that name belongs to one of the app's own tables")


def check_source_columns(layer: ManagedLayer, source: ManagedLayerSource) -> None:
    """Raise ValueError unless the source's settings fit its layer: it maps only to the
    layer's columns, and it says where each row's shape is."""
    unknown = sorted(set(source.mapping) - set(layer.columns))
    if unknown:
        raise ValueError(f"layer {layer.name} has no column(s) {unknown}")
    has_point = layer.geometry_type == "point" and source.longitude and source.latitude
    if not (source.geometry or has_point):
        raise ValueError("set geometry (a WKT column), or longitude and latitude for a point layer")


def generate_layer_table(layer: ManagedLayer) -> Table:
    """The data table a layer draws from: an id, the source each row came from, one text
    column per entry in the layer's columns, a numeric metric, and the geometry."""
    check_layer_names(layer)
    if layer.geometry_type not in GEOMETRY_TYPES:
        raise ValueError(f"layer {layer.name}: unknown geometry_type {layer.geometry_type!r}")
    geometry = Geometry(GEOMETRY_TYPES[layer.geometry_type], srid=4326, spatial_index=False)
    return Table(
        layer.name,
        # Its own MetaData, not Base.metadata, so Alembic never sees these tables.
        MetaData(naming_convention=NAMING_CONVENTION),
        Column("id", BigInteger, Identity(), primary_key=True),
        # managed_layer_sources.id. Lets one source be reloaded or removed without the others.
        Column("source_id", BigInteger, nullable=False),
        *(Column(name, Text) for name in layer.columns),
        Column("metric", Double),
        Column("geom", geometry, nullable=False),
        Index(f"ix_{layer.name}_source_id", "source_id"),
        Index(f"ix_{layer.name}_geom", "geom", postgresql_using="gist"),
    )
