"""The API's database connection: one engine for the process, one session per request."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from healthgps.models.utils.db import make_async_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

engine = make_async_engine(pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """A database session for one request, closed when the request ends."""
    async with SessionFactory() as session:
        yield session


# What a route asks for: `session: Session`.
Session = Annotated[AsyncSession, Depends(get_session)]
