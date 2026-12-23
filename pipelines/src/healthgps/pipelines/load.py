"""Load one source's CSV file into its layer's data table.

A load replaces that source's rows in one transaction, so it is safe to re-run. Rows from
the layer's other sources are left alone.
"""

import csv
import logging
import sys

import psycopg
from healthgps.models import (
    ManagedLayer,
    ManagedLayerSource,
    check_source_columns,
    generate_layer_table,
)
from healthgps.models.utils.db import libpq_conninfo
from healthgps.pipelines.settings import pipelines_settings

logger = logging.getLogger(__name__)

# Some source files carry very large free-text columns.
csv.field_size_limit(sys.maxsize)

EMPTY_VALUES = {"", "NULL", "N/A"}


def _clean(value: str | None) -> str | None:
    """Blank cells and the NULL / n/a markers in the source files become real nulls."""
    if value is None:
        return None
    value = value.strip()
    return None if value.upper() in EMPTY_VALUES else value


def _number(value: str | None) -> float | None:
    """A metric as a number, or None if the cell is empty or not a number."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _point(longitude: str | None, latitude: str | None) -> str | None:
    """A point as WKT text, or None if the coordinates are unusable."""
    try:
        x, y = float(longitude), float(latitude)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not (-180 <= x <= 180 and -90 <= y <= 90):
        return None
    return f"POINT({x} {y})"


def _csv_columns(source: ManagedLayerSource) -> list[str]:
    """Every CSV column the source's settings name."""
    shape = [source.geometry] if source.geometry else [source.longitude, source.latitude]
    metric = [source.metric] if source.metric else []
    return [*source.mapping.values(), *shape, *metric]


def load_source(layer: ManagedLayer, source: ManagedLayerSource) -> int:
    """Replace this source's rows in the layer's table with the rows of its CSV. Returns
    the number of rows loaded."""
    path = pipelines_settings.data_dir / source.csv
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")
    check_source_columns(layer, source)

    table = generate_layer_table(layer)
    columns = list(layer.columns)
    column_list = ", ".join(f'"{column}"' for column in [*columns, "metric", "geom"])
    text_columns = "".join(f'"{column}" text, ' for column in columns)
    select_list = ", ".join([*(f'"{column}"' for column in columns), "metric"])
    # PostGIS reads the WKT, so it is what rejects a malformed shape or one of the wrong type.
    geom = "ST_GeomFromText(geom, 4326)"
    if layer.geometry_type != "point":
        geom = f"ST_Multi({geom})"
    loaded = skipped = 0

    logger.info("%s: loading %s", layer.name, path)
    with psycopg.connect(libpq_conninfo()) as conn, conn.cursor() as cur:
        # Rows go to a temporary table first, so PostGIS can build the shapes on the way
        # into the real one.
        cur.execute(
            f"CREATE TEMP TABLE incoming ({text_columns}metric double precision, geom text) "
            "ON COMMIT DROP"
        )
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            missing = sorted(set(_csv_columns(source)) - set(reader.fieldnames or []))
            if missing:
                raise ValueError(f"{path.name} has no column(s) {missing}")
            with cur.copy(f"COPY incoming ({column_list}) FROM STDIN") as copy:
                for record in reader:
                    if source.geometry:
                        shape = _clean(record[source.geometry])
                    else:
                        shape = _point(record[source.longitude], record[source.latitude])
                    if shape is None:
                        skipped += 1
                        continue
                    # A layer column this source does not map stays empty.
                    values = [
                        _clean(record[source.mapping[column]]) if column in source.mapping else None
                        for column in columns
                    ]
                    metric = _number(record[source.metric]) if source.metric else None
                    copy.write_row([*values, metric, shape])
                    loaded += 1
        cur.execute(f'DELETE FROM "{table.name}" WHERE source_id = %s', [source.id])
        cur.execute(
            f'INSERT INTO "{table.name}" (source_id, {column_list}) '
            f"SELECT %s, {select_list}, {geom} FROM incoming",
            [source.id],
        )

    logger.info(
        "%s: %d rows loaded from %s, %d skipped (no usable shape)",
        layer.name,
        loaded,
        path.name,
        skipped,
    )
    return loaded
