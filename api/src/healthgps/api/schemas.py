"""The shapes of the API's responses. Keep the types in `ui/src/api.ts` in step with these."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Role(StrEnum):
    """What a signed-in user may do. GeoServer uses the same two roles for private layers."""

    PUBLIC = "public"  # non-authenticated users or users that can't see private layers
    RESEARCHER = "researcher"  # can see private layers and download data
    ADMIN = "admin"  # a researcher who can also manage layers


class User(BaseModel):
    """The signed-in user, read from their sign-in token. Returned by `/api/me`."""

    username: str
    email: str | None
    name: str | None
    role: Role


class Layer(BaseModel):
    """A published map layer, as the map and its layer list need it."""

    name: str
    title: str
    description: str | None
    # False for a private layer, which only signed-in users are given.
    is_public: bool
    feature_count: int
    # GeoServer layer to request over WMS, e.g. "healthgps:efos".
    wms_layer: str


class GeocodeResult(BaseModel):
    """A place found by the address search."""

    label: str
    lon: float
    lat: float
    # [west, south, east, north], so the map can fit the place. None for a bare point.
    bbox: list[float] | None = None


class ManagedSource(BaseModel):
    """A row of the managed_layer_sources table: one CSV file loaded into a layer."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    layer: str
    csv: str
    geometry: str | None
    longitude: str | None
    latitude: str | None
    metric: str | None
    mapping: dict[str, str]  # layer column -> CSV column
    # "pending", "ready", "deleting", or "failed: ..." with the reason.
    status: str
    row_count: int | None
    loaded_at: datetime | None


class ManagedLayer(BaseModel):
    """A row of the managed_layers table, with its sources, for the admin screen."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    title: str
    description: str | None
    is_public: bool
    geometry_type: str  # point, line or polygon
    columns: list[str]
    title_column: str | None
    description_column: str | None
    shape: str
    color: str
    size: int
    # "pending", "ready", "deleting", or "failed: ..." with the reason.
    status: str
    row_count: int | None
    published_at: datetime | None
    # Not on the layer's row: the route fills these in from managed_layer_sources.
    sources: list[ManagedSource] = []


class NewLayer(BaseModel):
    """What an admin sends to add a layer: what it holds and how it is drawn. Its data
    is added afterwards, as sources."""

    # Also the name of the data table: lowercase letters, digits and underscores.
    name: str
    title: str = Field(min_length=1)
    description: str | None = None
    is_public: bool = True

    geometry_type: Literal["point", "line", "polygon"] = "point"
    # The data table's text columns. Fixed once the layer is added.
    columns: list[str] = []
    # Which of those columns describe a feature when it is clicked.
    title_column: str | None = None
    description_column: str | None = None

    shape: Literal["circle", "square", "triangle", "star", "cross"] = "circle"
    color: str = Field("#1f77b4", pattern=r"^#[0-9a-fA-F]{6}$")
    size: int = Field(7, ge=1, le=50)

    @model_validator(mode="after")
    def check_columns(self) -> "NewLayer":
        for column in (self.title_column, self.description_column):
            if column is not None and column not in self.columns:
                raise ValueError(f"{column!r} is not one of the layer's columns")
        return self


class NewSource(BaseModel):
    """What an admin sends, along with a CSV file, to add a source to a layer: which of
    the file's columns to use."""

    # The CSV column(s) holding each row's shape: one column of WKT text, or (point
    # layers only) a longitude and a latitude column.
    geometry: str | None = None
    longitude: str | None = None
    latitude: str | None = None
    # The CSV column holding each row's score.
    metric: str | None = None
    # Layer column -> CSV column.
    mapping: dict[str, str] = {}


class LayerChanges(BaseModel):
    """What an admin sends to change a layer: the settings that can change after it is
    added. Its name, geometry type and columns cannot."""

    title: str = Field(min_length=1)
    description: str | None = None
    is_public: bool
    shape: Literal["circle", "square", "triangle", "star", "cross"]
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    size: int = Field(ge=1, le=50)


class FeatureProperties(BaseModel):
    """What the UI needs to describe any feature, whatever layer it is from."""

    id: int
    layer: str  # layer name, e.g. "efos"
    title: str | None  # this feature's label
    type: str  # what kind of thing it is: the layer's title
    description: str | None
    distance_m: float  # 0 when the location is inside the feature
    attributes: dict[str, Any]  # every other column of the row


class Feature(BaseModel):
    """A GeoJSON feature. The geometry can be a point, line or polygon."""

    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any]
    properties: FeatureProperties


class FeatureCollection(BaseModel):
    """A GeoJSON feature collection: the features found at a location, nearest first."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature]
