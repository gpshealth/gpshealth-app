"""Managing layers and their sources. Admins only."""

import asyncio
import shutil
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile
from healthgps.api.auth import AdminUser
from healthgps.api.db import Session
from healthgps.api.schemas import LayerChanges, ManagedLayer, ManagedSource, NewLayer, NewSource
from healthgps.api.settings import api_settings
from healthgps.api.tasks import queue_task
from healthgps.models import ManagedLayer as LayerRow
from healthgps.models import ManagedLayerSource as SourceRow
from healthgps.models import check_layer_names, check_source_columns
from pydantic import ValidationError
from sqlalchemy import Text, cast, func, select

router = APIRouter()


@router.get("/admin/managed-layers")
async def list_managed_layers(session: Session, user: AdminUser) -> list[ManagedLayer]:
    """Every layer, published or not, with its sources. Admins only."""
    layers = await session.scalars(select(LayerRow).order_by(LayerRow.name))
    sources = (await session.scalars(select(SourceRow).order_by(SourceRow.id))).all()
    managed_layers = []
    for layer in layers:
        managed = ManagedLayer.model_validate(layer)
        managed.sources = [
            ManagedSource.model_validate(source) for source in sources if source.layer == layer.name
        ]
        managed_layers.append(managed)
    return managed_layers


@router.post("/admin/managed-layers", status_code=202)
async def add_layer(new: NewLayer, session: Session, user: AdminUser) -> ManagedLayer:
    """Add a layer: what it holds and how it is drawn. Admins only.

    Adds the layer's row and queues the worker's `add_layer` task, which creates the
    (empty) data table and publishes it. The answer comes back before that is done; the
    row's `status` says how it went. Data is added afterwards, as sources.
    """
    row = LayerRow(**new.model_dump(exclude_none=True))
    try:
        check_layer_names(row)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    table_exists = await session.scalar(select(cast(func.to_regclass(new.name), Text)))
    if table_exists or await session.get(LayerRow, new.name):
        raise HTTPException(409, f"A layer or table named {new.name!r} already exists")

    session.add(row)
    await session.commit()
    await session.refresh(row)
    await queue_task("add_layer", layer=row.name)
    return ManagedLayer.model_validate(row)


@router.patch("/admin/managed-layers/{name}", status_code=202)
async def change_layer(
    name: str, changes: LayerChanges, session: Session, user: AdminUser
) -> ManagedLayer:
    """Change a layer's title, description, access or style. Admins only.

    Updates the row and queues the worker's `publish_layer` task, which passes the change
    on to GeoServer. Until that is done the layer's `status` is `pending`. The API itself
    applies a change of access at once.
    """
    row = await session.get(LayerRow, name)
    if row is None or row.status == "deleting":
        raise HTTPException(404, f"No layer named {name!r}")
    for setting, value in changes.model_dump().items():
        setattr(row, setting, value)
    row.status = "pending"
    await session.commit()
    sources = await session.scalars(
        select(SourceRow).where(SourceRow.layer == name).order_by(SourceRow.id)
    )
    await queue_task("publish_layer", layer=name)
    managed = ManagedLayer.model_validate(row)
    managed.sources = [ManagedSource.model_validate(source) for source in sources]
    return managed


@router.delete("/admin/managed-layers/{name}", status_code=202)
async def delete_layer(name: str, session: Session, user: AdminUser) -> ManagedLayer:
    """Delete a layer. Admins only.

    The layer leaves the map's layer list at once. The worker's `delete_layer` task then
    removes its GeoServer layer, its data table, its sources and their uploaded files,
    and its row.
    """
    row = await session.get(LayerRow, name)
    if row is None:
        raise HTTPException(404, f"No layer named {name!r}")
    row.published_at = None
    row.status = "deleting"
    await session.commit()
    sources = await session.scalars(
        select(SourceRow).where(SourceRow.layer == name).order_by(SourceRow.id)
    )
    await queue_task("delete_layer", layer=name)
    managed = ManagedLayer.model_validate(row)
    managed.sources = [ManagedSource.model_validate(source) for source in sources]
    return managed


@router.post("/admin/managed-layers/{name}/sources", status_code=202)
async def add_source(
    name: str,
    session: Session,
    user: AdminUser,
    settings: Annotated[str, Form(description="Which columns to use: a NewSource, as JSON")],
    file: UploadFile,
) -> ManagedSource:
    """Add a CSV file to a layer. Admins only.

    Saves the file, adds the source's row, and queues the worker's `load_source` task,
    which loads the file into the layer's data table. The answer comes back before that
    is done; the source's `status` says how it went.
    """
    layer = await session.get(LayerRow, name)
    if layer is None or layer.status == "deleting":
        raise HTTPException(404, f"No layer named {name!r}")
    try:
        new = NewSource.model_validate_json(settings)
    except ValidationError as error:
        # The validation error as one readable line.
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc']) or 'settings'}: {problem['msg']}"
            for problem in error.errors()
        )
        raise HTTPException(422, problems) from error
    row = SourceRow(layer=name, csv="", **new.model_dump())
    try:
        check_source_columns(layer, row)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if not file.size:
        raise HTTPException(422, "The file is empty")
    if file.size > api_settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {api_settings.max_upload_mb} MB")

    # The row first, to learn its id, which names the file.
    session.add(row)
    await session.flush()
    row.csv = f"uploads/{name}_{row.id}.csv"
    path = api_settings.data_dir / row.csv
    # Written under a temporary name, so the file appears under its own only when complete.
    path.parent.mkdir(exist_ok=True)
    part = path.with_name(path.name + ".part")
    with part.open("wb") as target:
        await asyncio.to_thread(shutil.copyfileobj, file.file, target)
    part.replace(path)
    try:
        await session.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    await session.refresh(row)
    await queue_task("load_source", source=row.id)
    return ManagedSource.model_validate(row)


@router.delete("/admin/managed-layers/{name}/sources/{source_id}", status_code=202)
async def delete_source(
    name: str, source_id: int, session: Session, user: AdminUser
) -> ManagedSource:
    """Delete one of a layer's sources. Admins only.

    The worker's `delete_source` task removes the source's rows from the layer's data
    table, its uploaded file and its row.
    """
    row = await session.get(SourceRow, source_id)
    if row is None or row.layer != name:
        raise HTTPException(404, f"Layer {name!r} has no source {source_id}")
    row.status = "deleting"
    await session.commit()
    await queue_task("delete_source", source=source_id)
    return ManagedSource.model_validate(row)
