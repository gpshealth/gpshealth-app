"""Tasks the worker can run.

`startup` is queued automatically each time the worker starts. Any task can also be
triggered by hand:

    python -m healthgps.pipelines trigger <task> [--layer NAME] [--source ID]

or from the Makefile (`make init`, `make load`, `make publish`, `make add-layer`,
`make delete-layer`, `make load-source`, `make delete-source`, `make tiger`).
"""

import logging
import subprocess
from datetime import UTC, datetime

from healthgps.models import ManagedLayer, ManagedLayerSource, generate_layer_table
from healthgps.models.utils.db import make_engine
from healthgps.pipelines import geoserver, load, tiger
from healthgps.pipelines.app import app
from healthgps.pipelines.settings import pipelines_settings
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
engine = make_engine()


# --- steps: plain functions, used by the tasks below ---------------------------------


def migrate() -> None:
    """Create or update the database tables (Alembic)."""
    subprocess.run(["alembic", "upgrade", "head"], cwd=pipelines_settings.models_dir, check=True)


def layer_names(only: str | None = None) -> list[str]:
    with Session(engine) as session:
        query = select(ManagedLayer.name).order_by(ManagedLayer.name)
        if only:
            query = query.where(ManagedLayer.name == only)
        names = list(session.scalars(query))
    if only and not names:
        raise KeyError(f"no layer named {only!r} in the managed_layers table")
    return names


def source_ids(layer: str | None = None, never_loaded: bool = False) -> list[int]:
    with Session(engine) as session:
        query = select(ManagedLayerSource.id).order_by(ManagedLayerSource.id)
        if layer:
            query = query.where(ManagedLayerSource.layer == layer)
        if never_loaded:
            query = query.where(ManagedLayerSource.loaded_at.is_(None))
        return list(session.scalars(query))


def record_failure(
    row: type[ManagedLayer] | type[ManagedLayerSource], key: str | int, error: Exception
) -> None:
    """Write why a step failed to the layer's or source's status, where the admin page
    shows it."""
    message = str(error).strip()
    reason = message.splitlines()[0][:300] if message else type(error).__name__
    with Session(engine) as session:
        found = session.get(row, key)
        if found is not None:
            found.status = f"failed: {reason}"
            session.commit()


def count_rows(session: Session, layer: ManagedLayer) -> None:
    """Record how many rows the layer's data table holds, over all its sources."""
    table = generate_layer_table(layer)
    layer.row_count = session.scalar(select(func.count()).select_from(table))


def remove_upload(csv: str) -> None:
    """Delete a source's file if it was uploaded. A CSV placed in ./data by hand is kept."""
    path = pipelines_settings.data_dir / csv
    if path.parent == pipelines_settings.data_dir / "uploads":
        path.unlink(missing_ok=True)


def publish_one(name: str) -> None:
    """Create the layer's data table if it is not there, create or update its GeoServer
    layer, then record when on the layer."""
    try:
        with Session(engine) as session:
            layer = session.get_one(ManagedLayer, name)
            generate_layer_table(layer).create(engine, checkfirst=True)
            geoserver.publish_layer(layer)
            layer.published_at = datetime.now(UTC)
            layer.status = "ready"
            session.commit()
    except Exception as error:
        record_failure(ManagedLayer, name, error)
        raise


def load_one(source_id: int) -> None:
    """Fill a layer's data table with one source's CSV, then record the result on the
    source and the new total on the layer."""
    try:
        with Session(engine) as session:
            source = session.get_one(ManagedLayerSource, source_id)
            layer = session.get_one(ManagedLayer, source.layer)
            generate_layer_table(layer).create(engine, checkfirst=True)
            source.row_count = load.load_source(layer, source)
            source.loaded_at = datetime.now(UTC)
            source.status = "ready"
            count_rows(session, layer)
            session.commit()
    except Exception as error:
        record_failure(ManagedLayerSource, source_id, error)
        raise


def delete_source_one(source_id: int) -> None:
    """Remove one source: its rows in the data table, its uploaded file and its own row."""
    try:
        with Session(engine) as session:
            source = session.get_one(ManagedLayerSource, source_id)
            layer = session.get_one(ManagedLayer, source.layer)
            table = generate_layer_table(layer)
            csv = source.csv
            session.execute(delete(table).where(table.c.source_id == source_id))
            session.delete(source)
            count_rows(session, layer)
            session.commit()
            remove_upload(csv)
    except Exception as error:
        record_failure(ManagedLayerSource, source_id, error)
        raise
    logger.info("deleted source %s of layer %s", source_id, layer.name)


def delete_one(name: str) -> None:
    """Remove a layer everywhere: from GeoServer, then its data table, its sources and
    their uploaded files, and its row. Each part is fine with the thing being gone
    already, so a failed delete can be re-run."""
    try:
        with Session(engine) as session:
            layer = session.get_one(ManagedLayer, name)
            try:
                table = generate_layer_table(layer)
            except ValueError:
                # Unusable settings: the layer never got a table or a GeoServer layer.
                table = None
            if table is not None:
                geoserver.unpublish_layer(name)
                table.drop(engine, checkfirst=True)
            files = session.scalars(
                select(ManagedLayerSource.csv).where(ManagedLayerSource.layer == name)
            ).all()
            # Deleting the layer's row deletes its sources' rows with it.
            session.delete(layer)
            session.commit()
            for csv in files:
                remove_upload(csv)
    except Exception as error:
        record_failure(ManagedLayer, name, error)
        raise
    logger.info("deleted layer %s", name)


# --- tasks ---------------------------------------------------------------------------


@app.task(queue="default")
def startup() -> None:
    """Bring everything up to date. Runs when the worker starts, and is safe to repeat:
    it publishes every layer and loads only the sources that have never been loaded.

    A layer or source that fails does not hold up the others. Its status says why, and
    the task ends as failed once everything has had its turn."""
    migrate()
    failed = []
    for name in layer_names():
        try:
            publish_one(name)
        except Exception:
            logger.exception("%s: publish failed", name)
            failed.append(f"layer {name}")
    for source_id in source_ids(never_loaded=True):
        try:
            load_one(source_id)
        except Exception:
            logger.exception("source %s: load failed", source_id)
            failed.append(f"source {source_id}")
    if failed:
        raise RuntimeError(f"startup finished, but these failed: {', '.join(failed)}")
    logger.info("startup finished")


@app.task(queue="default")
def add_layer(layer: str) -> None:
    """Put a new layer on the map: create its (empty) data table and publish it."""
    publish_one(layer)


@app.task(queue="default")
def publish_layer(layer: str | None = None) -> None:
    """Create or update the GeoServer layer for one layer, or for all layers."""
    for name in layer_names(only=layer):
        publish_one(name)


@app.task(queue="default")
def delete_layer(layer: str) -> None:
    """Remove a layer: its GeoServer layer, its data table, its sources and its row."""
    delete_one(layer)


@app.task(queue="default")
def load_source(source: int) -> None:
    """Load (or reload) one source's CSV into its layer's data table."""
    load_one(source)


@app.task(queue="default")
def load_csv(layer: str | None = None) -> None:
    """Reload every source of one layer, or of all layers."""
    if layer:
        layer_names(only=layer)  # raises if there is no such layer
    for source_id in source_ids(layer=layer):
        load_one(source_id)


@app.task(queue="default")
def delete_source(source: int) -> None:
    """Remove one source: its rows, its uploaded file and its row."""
    delete_source_one(source)


# One task per TIGER layer, so they can be loaded side by side. They are async, so they
# leave the worker's event loop free. The lock keeps two jobs for the same layer from
# running at once. A failure has no managed layer or source to record it on: it is in
# the job's status and the worker's log.


@app.task(queue="default", lock="tiger_state")
async def load_tiger_states(year: int) -> None:
    """Download and load the TIGER/Line states for a year, unless already loaded."""
    await tiger.load("state", year)


@app.task(queue="default", lock="tiger_county")
async def load_tiger_counties(year: int) -> None:
    """Download and load the TIGER/Line counties for a year, unless already loaded."""
    await tiger.load("county", year)


@app.periodic(cron="0 * * * *")
@app.task(queue="default")
async def heartbeat(timestamp: int) -> None:
    """Placeholder scheduled task: prints once an hour, on the hour."""
    scheduled_for = datetime.fromtimestamp(timestamp, tz=UTC).isoformat()
    print(f"Hello from the pipelines worker; hourly tick scheduled for {scheduled_for}")


# Tasks that can be triggered by name from the command line.
TRIGGERABLE = {
    "startup": startup,
    "add_layer": add_layer,
    "publish_layer": publish_layer,
    "delete_layer": delete_layer,
    "load_source": load_source,
    "load_csv": load_csv,
    "delete_source": delete_source,
    "load_tiger_states": load_tiger_states,
    "load_tiger_counties": load_tiger_counties,
}
# Tasks that work on exactly one layer or one source, so they need its name or id.
NEED_A_LAYER = {"add_layer", "delete_layer"}
NEED_A_SOURCE = {"load_source", "delete_source"}
# Tasks that load one TIGER year, so they need the year.
NEED_A_YEAR = {"load_tiger_states", "load_tiger_counties"}
