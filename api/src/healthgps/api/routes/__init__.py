"""The API's routes. `main.py` serves them all under `/api`.

One file per group of routes: `layers.py` (the map's layer list), `features.py` (what is
at a location), `geocode.py` (address search), `admin.py` (managing layers and their
sources) and `auth.py` (the sign-in session cookie). The two routes that
belong to no group are here.
"""

from fastapi import APIRouter
from healthgps.api.auth import CurrentUser
from healthgps.api.db import Session
from healthgps.api.routes import admin, auth, features, geocode, layers
from healthgps.api.schemas import User
from sqlalchemy import text

router = APIRouter()
router.include_router(layers.router)
router.include_router(features.router)
router.include_router(geocode.router)
router.include_router(admin.router)
router.include_router(auth.router)


@router.get("/health")
async def health(session: Session) -> dict[str, str]:
    """Says the API is up and can reach the database."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/me")
async def me(user: CurrentUser) -> User:
    """Who is signed in, and their role."""
    return user
