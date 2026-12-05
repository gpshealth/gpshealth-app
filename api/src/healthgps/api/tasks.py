"""Hands work to the pipelines worker.

The worker's job queue is a table in Postgres. Queuing a task adds a row to it; the
worker is told at once and runs the task. The API only names the task, so it does not
import the worker's code.
"""

from healthgps.models.utils.db import libpq_conninfo
from procrastinate import App, PsycopgConnector

# Opened and closed with the API (see main.py).
queue = App(connector=PsycopgConnector(conninfo=libpq_conninfo()))


async def queue_task(task: str, **arguments: str | int) -> None:
    """Queue one of the worker's tasks (a function in its tasks.py), with its arguments:
    `layer="efos"` or `source=3`."""
    name = f"healthgps.pipelines.tasks.{task}"
    await queue.configure_task(name=name, queue="default").defer_async(**arguments)
