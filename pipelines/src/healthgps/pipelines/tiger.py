"""Download the Census Bureau's TIGER/Line boundary files and load them into the
background tables (`tiger_states`, `tiger_counties`).

Each level is loaded once per year: a load is skipped when its table already has rows for
that year, and a zip already in the downloads folder is not downloaded again.
"""

import json
import logging
import shutil
import urllib.request
from pathlib import Path

import psycopg
import shapefile
from healthgps.models import TigerCounty, TigerState
from healthgps.models.utils.db import libpq_conninfo
from healthgps.pipelines.settings import pipelines_settings

logger = logging.getLogger(__name__)

# TIGER/Line files are in NAD83. The tables are in WGS 84, like every geometry here.
TIGER_SRID = 4269

# Level -> its table, and its national file under TIGER<year>/ on the Census Bureau's
# server. A table's columns, other than year and geom, are the file's fields in lowercase.
LEVELS = {
    "state": (TigerState, "STATE/tl_{year}_us_state.zip"),
    "county": (TigerCounty, "COUNTY/tl_{year}_us_county.zip"),
}


def download(path: str, year: int) -> Path:
    """The level's zip for the year, downloaded into the downloads folder unless it is
    there already."""
    name = path.format(year=year)
    target = pipelines_settings.downloads_dir / "tiger" / str(year) / Path(name).name
    if target.exists():
        logger.info("%s: already downloaded", target.name)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"{pipelines_settings.tiger_url.rstrip('/')}/TIGER{year}/{name}"
    logger.info("downloading %s", url)
    # Written under another name first, so an interrupted download is never taken as done.
    partial = target.with_name(target.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out)
    partial.rename(target)
    return target


def is_loaded(table: str, year: int) -> bool:
    with psycopg.connect(libpq_conninfo()) as conn:
        row = conn.execute(f'SELECT EXISTS (SELECT 1 FROM "{table}" WHERE year = %s)', [year])
        return row.fetchone()[0]


def load(level: str, year: int) -> int:
    """Load one level's boundaries for a year, unless they are loaded already. Returns the
    number of rows loaded (0 when skipped)."""
    model, path = LEVELS[level]
    table = model.__table__.name
    if is_loaded(table, year):
        logger.info("%s %s: already loaded, skipped", table, year)
        return 0

    zip_path = download(path, year)
    columns = [c.name for c in model.__table__.columns if c.name not in ("year", "geom")]
    column_list = ", ".join(f'"{column}"' for column in columns)
    loaded = 0

    logger.info("%s %s: loading %s", table, year, zip_path.name)
    with psycopg.connect(libpq_conninfo()) as conn, conn.cursor() as cur:
        # Rows go to a temporary table first, so PostGIS can build the shapes on the way
        # into the real one.
        cur.execute(
            f"CREATE TEMP TABLE incoming ON COMMIT DROP AS "
            f'SELECT {column_list} FROM "{table}" WITH NO DATA'
        )
        cur.execute("ALTER TABLE incoming ADD COLUMN geojson text")
        with shapefile.Reader(zip_path) as reader:
            fields = {field[0] for field in reader.fields[1:]}
            missing = sorted({column.upper() for column in columns} - fields)
            if missing:
                raise ValueError(f"{zip_path.name} has no field(s) {missing}")
            with cur.copy(f"COPY incoming ({column_list}, geojson) FROM STDIN") as copy:
                for item in reader.iterShapeRecords():
                    record = item.record.as_dict()
                    shape = json.dumps(item.shape.__geo_interface__)
                    copy.write_row([*(record[column.upper()] for column in columns), shape])
                    loaded += 1
        cur.execute(
            f'INSERT INTO "{table}" (year, {column_list}, geom) '
            f"SELECT %s, {column_list}, "
            f"ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(geojson), {TIGER_SRID}), 4326)) "
            f"FROM incoming",
            [year],
        )

    logger.info("%s %s: %d rows loaded", table, year, loaded)
    return loaded
