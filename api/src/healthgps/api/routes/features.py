"""What is at a location on the map."""

import json
import math
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from geoalchemy2 import Geography
from healthgps.api.auth import OptionalUser
from healthgps.api.constants import METERS_PER_DEGREE
from healthgps.api.db import Session
from healthgps.api.schemas import Feature, FeatureCollection, FeatureProperties
from healthgps.models import ManagedLayer as LayerRow
from healthgps.models import generate_layer_table
from sqlalchemy import cast, func, select

router = APIRouter()


@router.get("/features")
async def features_at(
    session: Session,
    user: OptionalUser,
    lon: Annotated[float, Query(ge=-180, le=180)],
    lat: Annotated[float, Query(ge=-90, le=90)],
    radius_m: Annotated[float, Query(gt=0, le=50_000)] = 1_000,
    layers: Annotated[list[str] | None, Query(description="Layer names; default all")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> FeatureCollection:
    """Features at a location, nearest first, as GeoJSON.

    A feature matches if the location is inside it or within `radius_m` of it, so the
    same query serves points, lines and polygons. Private layers are only searched for a
    signed-in user; to anyone else they do not exist.
    """
    # Only published layers: one still being added has no data table yet, and one being
    # deleted is about to lose it.
    query = select(LayerRow).where(LayerRow.published_at.is_not(None))
    if user is None:
        query = query.where(LayerRow.is_public)
    available = {row.name: row for row in await session.scalars(query)}
    names = layers or list(available)
    unknown = [name for name in names if name not in available]
    if unknown:
        raise HTTPException(status_code=404, detail=f"Unknown layer(s): {', '.join(unknown)}")

    point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
    # Coarse filter in degrees so the spatial index is used; the exact check in metres follows.
    # A degree of longitude shrinks with latitude, so widen the bound accordingly.
    degrees = radius_m / (METERS_PER_DEGREE * max(math.cos(math.radians(lat)), 0.01))

    features: list[Feature] = []
    for name in names:
        layer = available[name]
        table = generate_layer_table(layer)
        # Distance in metres from the location to the nearest part of the geometry.
        distance_m = func.ST_Distance(cast(table.c.geom, Geography), cast(point, Geography))
        stmt = (
            select(
                table,
                func.ST_AsGeoJSON(table.c.geom).label("geojson"),
                distance_m.label("distance_m"),
            )
            .where(func.ST_DWithin(table.c.geom, point, degrees), distance_m <= radius_m)
            .order_by(distance_m)
            .limit(limit)
        )
        for row in (await session.execute(stmt)).mappings():
            attributes = {
                column: row[column]
                for column in table.columns.keys()
                if column not in ("id", "source_id", "geom")
            }
            description = attributes.get(layer.description_column or "")
            features.append(
                Feature(
                    geometry=json.loads(row["geojson"]),
                    properties=FeatureProperties(
                        id=row["id"],
                        layer=layer.name,
                        title=attributes.get(layer.title_column or ""),
                        type=layer.title,
                        description=description,
                        distance_m=round(row["distance_m"], 1),
                        attributes=attributes,
                    ),
                )
            )

    features.sort(key=lambda feature: feature.properties.distance_m)
    return FeatureCollection(features=features[:limit])
