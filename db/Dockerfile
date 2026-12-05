# Built from the official Postgres image because postgis/postgis publishes amd64 only;
# this runs natively on both Apple Silicon and x86.
FROM postgres:17-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-17-postgis-3 \
        postgresql-17-postgis-3-scripts \
    && rm -rf /var/lib/apt/lists/*
