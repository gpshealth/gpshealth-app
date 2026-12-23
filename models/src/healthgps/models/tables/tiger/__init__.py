"""Background tables from the Census Bureau's TIGER/Line boundary files, one per level.

To add a level (tracts, block groups), add a file for its table here, import it below and
in `tables/__init__.py`, make its migration, and add it to `LEVELS` in the pipelines'
`tiger.py`.
"""

from healthgps.models.tables.tiger.county import TigerCounty
from healthgps.models.tables.tiger.state import TigerState

__all__ = ["TigerCounty", "TigerState"]
