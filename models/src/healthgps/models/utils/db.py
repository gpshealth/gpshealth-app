"""Database connection settings and engine factories, read from POSTGRES_* environment variables."""

import os

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def database_url() -> URL:
    """SQLAlchemy URL. The psycopg 3 driver serves both sync and async engines."""
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("POSTGRES_USER", "healthgps"),
        password=os.environ.get("POSTGRES_PASSWORD", "healthgps"),
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "healthgps"),
    )


def libpq_conninfo() -> str:
    """Plain libpq URL, for code that talks to psycopg directly (COPY, Procrastinate)."""
    return database_url().set(drivername="postgresql").render_as_string(hide_password=False)


def make_engine(**kwargs) -> Engine:
    return create_engine(database_url(), **kwargs)


def make_async_engine(**kwargs) -> AsyncEngine:
    return create_async_engine(database_url(), **kwargs)
