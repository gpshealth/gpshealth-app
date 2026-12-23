"""The map's layer list."""

from fastapi import APIRouter
from healthgps.api.auth import OptionalUser
from healthgps.api.db import Session
from healthgps.api.schemas import Layer
from healthgps.api.settings import api_settings
from healthgps.models import ManagedLayer as LayerRow
from sqlalchemy import select

router = APIRouter()


@router.get("/layers")
async def list_layers(session: Session, user: OptionalUser) -> list[Layer]:
    """The published map layers this caller may see: public ones, plus private ones when
    signed in."""
    query = select(LayerRow).where(LayerRow.published_at.is_not(None)).order_by(LayerRow.title)
    if user is None:
        query = query.where(LayerRow.is_public)
    rows = await session.scalars(query)
    return [
        Layer(
            name=row.name,
            title=row.title,
            description=row.description,
            is_public=row.is_public,
            feature_count=row.row_count or 0,
            wms_layer=f"{api_settings.geoserver_workspace}:{row.name}",
        )
        for row in rows
    ]
