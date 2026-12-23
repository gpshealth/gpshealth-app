"""The `tiger_states` table: state boundaries from the Census Bureau's TIGER/Line files.

A background table: the worker fills it from the national state file for a year
(`tl_<year>_us_state.zip`). Its columns other than `year` and `geom` are the file's fields,
in lowercase.
"""

from geoalchemy2 import Geometry
from healthgps.models.tables.base import Base
from sqlalchemy import BigInteger, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column


class TigerState(Base):
    """
    One state (or equivalent: DC, Puerto Rico, the island areas),
    valid for a given census year.

    See https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html
    for more details
    """

    __tablename__ = "tiger_states"
    __table_args__ = (Index("ix_tiger_states_geom", "geom", postgresql_using="gist"),)

    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    geoid: Mapped[str] = mapped_column(Text, primary_key=True)
    statefp: Mapped[str] = mapped_column(Text)
    stusps: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    region: Mapped[str] = mapped_column(Text)
    division: Mapped[str] = mapped_column(Text)
    aland: Mapped[int] = mapped_column(BigInteger)
    awater: Mapped[int] = mapped_column(BigInteger)
    geom: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
