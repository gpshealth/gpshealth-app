"""Procrastinate application. The job queue lives in Postgres, so there is no separate broker."""

from healthgps.models.utils.db import libpq_conninfo
from procrastinate import App, PsycopgConnector

app = App(
    connector=PsycopgConnector(conninfo=libpq_conninfo()),
    import_paths=["healthgps.pipelines.tasks"],
)
