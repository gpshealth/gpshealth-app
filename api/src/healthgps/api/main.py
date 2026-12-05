"""The FastAPI app that uvicorn serves (`healthgps.api.main:app`)."""

from collections.abc import AsyncGenerator

from fastapi import FastAPI
from healthgps.api.routes import router
from healthgps.api.tasks import queue


async def keep_task_queue_open(app: FastAPI) -> AsyncGenerator[None]:
    """Open the connection to the worker's job queue when the API starts, and close it
    when the API stops. FastAPI runs the part before `yield` at startup and the rest at
    shutdown."""
    async with queue.open_async():
        yield


# Everything is served under /api so the UI's dev server (and later a reverse proxy)
# can forward one path prefix without rewriting it.
app = FastAPI(
    title="HealthGPS API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=keep_task_queue_open,
)
app.include_router(router, prefix="/api")
