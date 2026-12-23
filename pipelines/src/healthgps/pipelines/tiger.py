"""Download the Census Bureau's TIGER/Line boundary files and load them into the
background tables (`tiger_states`, `tiger_counties`).

Each layer-year is loaded once: a load is skipped when its table already has rows for
that year, and a zip already in the downloads folder is not downloaded again.

A load has three steps:

1. Download every file, several at a time, and wait for all of them. A failed download
   stops the load before the database is touched.
2. Load the files into a staging table, several at a time, each on its own connection.
   PostGIS builds the shapes here, spread across those connections.
3. Move the staged rows into the real table in one transaction, then drop the staging
   table. A year is therefore either loaded whole or not at all.

Everything is async, so a worker running several jobs at once is never held up by one of
them: downloads and database calls are awaited, and reading a shapefile (which has no
async API) runs in a thread.
"""

import asyncio
import fnmatch
import itertools
import json
import logging
import re
from pathlib import Path

import httpx
import psycopg
import shapefile
from healthgps.models import TigerCounty, TigerState
from healthgps.models.utils.db import libpq_conninfo
from healthgps.pipelines.settings import pipelines_settings

logger = logging.getLogger(__name__)

# TIGER/Line files are in NAD83. The tables are in WGS 84, like every geometry here.
TIGER_SRID = 4269

# Layer -> its table, and its file(s) under TIGER<year>/ on the Census Bureau's server. A
# `*` in the file name loads every matching file in that folder into the layer (tracts
# and block groups come one file per state). A table's columns, other than year and geom,
# are the files' fields in lowercase.
LAYERS = {
    "state": (TigerState, "STATE/tl_{year}_us_state.zip"),
    "county": (TigerCounty, "COUNTY/tl_{year}_us_county.zip"),
}

# Most files one load downloads at a time.
DOWNLOAD_CONCURRENCY = 4
# Most files one load writes to the database at a time, each on its own connection.
UPLOAD_CONCURRENCY = 4
# Shapefile rows read per step in the reading thread.
ROWS_PER_STEP = 500


async def connect() -> psycopg.AsyncConnection:
    return await psycopg.AsyncConnection.connect(libpq_conninfo())


async def list_files(client: httpx.AsyncClient, folder_url: str, pattern: str) -> list[str]:
    """The names in a folder on the Census Bureau's server that match a `*` pattern."""
    response = await client.get(f"{folder_url}/")
    response.raise_for_status()
    # The listing is an HTML page. Its files are links to a bare name; its other links
    # (column sorting, the parent folder, the rest of census.gov) hold a `?` or a `/`.
    names = set(re.findall(r'href="([^"/?]+)"', response.text))
    return sorted(fnmatch.filter(names, pattern))


async def download(client: httpx.AsyncClient, url: str, target: Path) -> Path:
    """Download one file to target, unless it is there already."""
    if target.exists():
        logger.info("%s: already downloaded", target.name)
        return target
    logger.info("downloading %s", url)
    # Written under another name first, so an interrupted download is never taken as done.
    partial = target.with_name(target.name + ".part")
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        with partial.open("wb") as out:
            async for chunk in response.aiter_bytes(1 << 20):
                await asyncio.to_thread(out.write, chunk)
    partial.rename(target)
    return target


async def download_all(path: str, year: int) -> list[Path]:
    """A layer's file(s) for the year, each downloaded into the downloads folder unless it
    is there already, several at a time. Returns once all are there."""
    folder, pattern = path.format(year=year).rsplit("/", 1)
    folder_url = f"{pipelines_settings.tiger_url.rstrip('/')}/TIGER{year}/{folder}"
    target_dir = pipelines_settings.downloads_dir / "tiger" / str(year)
    target_dir.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        names = await list_files(client, folder_url, pattern) if "*" in pattern else [pattern]
        if not names:
            raise FileNotFoundError(f"no file matches {pattern} in {folder_url}")
        limit = asyncio.Semaphore(DOWNLOAD_CONCURRENCY)

        async def one(name: str) -> Path:
            async with limit:
                return await download(client, f"{folder_url}/{name}", target_dir / name)

        # A TaskGroup cancels the other downloads if one fails.
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(one(name)) for name in names]
    return [task.result() for task in tasks]


async def load_file_rows(zip_path: Path, staging: str, columns: list[str], year: int) -> int:
    """Load one zip's rows, with their shapes built, into the staging table, on a
    connection of its own. Returns the number of rows."""

    def read_rows(items) -> list[list]:
        """The shapefile's next rows, as values for `incoming`. Runs in a thread."""
        return [
            [
                *(item.record[column.upper()] for column in columns),
                json.dumps(item.shape.__geo_interface__),
            ]
            for item in itertools.islice(items, ROWS_PER_STEP)
        ]

    column_list = ", ".join(f'"{column}"' for column in columns)
    reader = await asyncio.to_thread(shapefile.Reader, zip_path)
    try:
        fields = {field[0] for field in reader.fields[1:]}
        missing = sorted({column.upper() for column in columns} - fields)
        if missing:
            raise ValueError(f"{zip_path.name} has no field(s) {missing}")
        items = reader.iterShapeRecords()
        count = 0
        async with await connect() as conn, conn.cursor() as cur:
            # A temporary table belongs to this connection alone, so every file has its own.
            await cur.execute(
                f"CREATE TEMP TABLE incoming ON COMMIT DROP AS "
                f'SELECT {column_list} FROM "{staging}" WITH NO DATA'
            )
            await cur.execute("ALTER TABLE incoming ADD COLUMN geojson text")
            async with cur.copy(f"COPY incoming ({column_list}, geojson) FROM STDIN") as copy:
                while rows := await asyncio.to_thread(read_rows, items):
                    for row in rows:
                        await copy.write_row(row)
                    count += len(rows)
            await cur.execute(
                f'INSERT INTO "{staging}" (year, {column_list}, geom) '
                f"SELECT %s, {column_list}, ST_Multi(ST_Transform("
                f"ST_SetSRID(ST_GeomFromGeoJSON(geojson), {TIGER_SRID}), 4326)) "
                f"FROM incoming",
                [year],
            )
        return count
    finally:
        await asyncio.to_thread(reader.close)


async def is_loaded(table: str, year: int) -> bool:
    async with await connect() as conn:
        cur = await conn.execute(f'SELECT EXISTS (SELECT 1 FROM "{table}" WHERE year = %s)', [year])
        return (await cur.fetchone())[0]


async def load(layer: str, year: int) -> int:
    """Load one layer's boundaries for a year, unless they are loaded already. Returns the
    number of rows loaded (0 when skipped)."""
    model, path = LAYERS[layer]
    table = model.__table__.name
    if await is_loaded(table, year):
        logger.info("%s %s: already loaded, skipped", table, year)
        return 0

    # 1. Every file, before any is loaded.
    zip_paths = await download_all(path, year)

    # 2. Each file into the staging table. It has the real table's columns but no keys or
    # indexes, and is unlogged, so writing to it is cheap. Its name starts with "_", which
    # a managed layer's never does. The task's lock means one load per layer at a time.
    columns = [c.name for c in model.__table__.columns if c.name not in ("year", "geom")]
    column_list = ", ".join(f'"{column}"' for column in columns)
    staging = f"_load_{table}"
    async with await connect() as conn:
        await conn.execute(f'DROP TABLE IF EXISTS "{staging}"')
        await conn.execute(f'CREATE UNLOGGED TABLE "{staging}" (LIKE "{table}")')
    try:
        limit = asyncio.Semaphore(UPLOAD_CONCURRENCY)

        async def one(zip_path: Path) -> int:
            async with limit:
                logger.info("%s %s: loading %s", table, year, zip_path.name)
                return await load_file_rows(zip_path, staging, columns, year)

        # A TaskGroup cancels the other files if one fails.
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(one(zip_path)) for zip_path in zip_paths]
        loaded = sum(task.result() for task in tasks)

        # 3. All of it into the real table at once.
        async with await connect() as conn:
            await conn.execute(
                f'INSERT INTO "{table}" (year, {column_list}, geom) '
                f'SELECT year, {column_list}, geom FROM "{staging}"'
            )
    finally:
        async with await connect() as conn:
            await conn.execute(f'DROP TABLE IF EXISTS "{staging}"')

    logger.info("%s %s: %d rows loaded from %d file(s)", table, year, loaded, len(zip_paths))
    return loaded
