from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from healthgps.models import Base
from healthgps.models.utils.db import make_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # Ignore tables that exist in the database but that our models don't define:
    # the job queue's tables (Procrastinate) and PostGIS's own.
    if type_ == "table" and reflected and compare_to is None:
        return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def run_migrations_online() -> None:
    engine = make_engine()
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            # GeoAlchemy2 helpers: render geometry columns and spatial indexes correctly.
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode is not configured; run against the database.")

run_migrations_online()
