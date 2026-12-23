"""The `tiger_counties` table: county boundaries from the Census Bureau's TIGER/Line files.

A background table: the worker fills it from the national county file for a year
(`tl_<year>_us_county.zip`). Its columns other than `year` and `geom` are the file's
fields, in lowercase.
"""

from geoalchemy2 import Geometry
from healthgps.models.tables.base import Base
from sqlalchemy import BigInteger, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column


class TigerCounty(Base):
    """One county (or equivalent: parish, borough, independent city) in one TIGER year."""

    __tablename__ = "tiger_counties"
    __table_args__ = (Index("ix_tiger_counties_geom", "geom", postgresql_using="gist"),)

    # The TIGER release the row came from. Several years can be loaded side by side.
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    # State FIPS + county FIPS, e.g. "24031" for Montgomery County, Maryland.
    geoid: Mapped[str] = mapped_column(Text, primary_key=True)
    statefp: Mapped[str] = mapped_column(Text, index=True)
    countyfp: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    # The name with its kind, e.g. "Montgomery County".
    namelsad: Mapped[str] = mapped_column(Text)
    # Land and water area, in square metres.
    aland: Mapped[int] = mapped_column(BigInteger)
    awater: Mapped[int] = mapped_column(BigInteger)
    geom: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
