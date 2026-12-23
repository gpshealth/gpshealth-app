// Types mirror api/src/healthgps/api/schemas.py. Once the API grows, generate these
// from /api/openapi.json instead of maintaining them by hand.

export interface Layer {
  name: string;
  title: string;
  description: string | null;
  /** False for a private layer, which only signed-in users are given. */
  is_public: boolean;
  feature_count: number;
  wms_layer: string;
}

/** What the UI needs to describe any feature, whatever layer it is from. */
export interface FeatureProperties {
  id: number;
  /** Layer name, e.g. "efos". */
  layer: string;
  /** This feature's label. */
  title: string | null;
  /** What kind of thing it is: the layer's title. */
  type: string;
  description: string | null;
  /** 0 when the location is inside the feature. */
  distance_m: number;
  /** Every other column of the row. */
  attributes: Record<string, unknown>;
}

/** A GeoJSON feature. The geometry can be a point, line or polygon. */
export interface Feature {
  type: "Feature";
  geometry: { type: string; coordinates: unknown };
  properties: FeatureProperties;
}

export interface FeatureCollection {
  type: "FeatureCollection";
  features: Feature[];
}

/** A place found by the address search. */
export interface GeocodeResult {
  label: string;
  lon: number;
  lat: number;
  /** [west, south, east, north]; null for a bare point. */
  bbox: [number, number, number, number] | null;
}

/** Who is signed in, as returned by /api/me. */
export interface Me {
  username: string;
  email: string | null;
  name: string | null;
  /** An admin is a researcher who can also manage layers. */
  role: "researcher" | "admin";
}

/** A row of the managed_layer_sources table: one CSV file loaded into a layer. */
export interface ManagedSource {
  id: number;
  layer: string;
  csv: string;
  geometry: string | null;
  longitude: string | null;
  latitude: string | null;
  metric: string | null;
  /** Layer column -> CSV column. */
  mapping: Record<string, string>;
  /** "pending", "ready", "deleting", or "failed: ..." with the reason. */
  status: string;
  row_count: number | null;
  loaded_at: string | null;
}

/** A row of the managed_layers table, with its sources, for the Layers page. */
export interface ManagedLayer {
  name: string;
  title: string;
  description: string | null;
  is_public: boolean;
  /** point, line or polygon. */
  geometry_type: "point" | "line" | "polygon";
  columns: string[];
  title_column: string | null;
  description_column: string | null;
  shape: NewLayer["shape"];
  color: string;
  size: number;
  /** "pending", "ready", "deleting", or "failed: ..." with the reason. */
  status: string;
  row_count: number | null;
  published_at: string | null;
  sources: ManagedSource[];
}

/** What an admin sends to add a layer. Its data is added afterwards, as sources. */
export interface NewLayer {
  /** Also the name of the data table: lowercase letters, digits and underscores. */
  name: string;
  title: string;
  description: string | null;
  is_public: boolean;
  geometry_type: "point" | "line" | "polygon";
  /** The data table's text columns. Fixed once the layer is added. */
  columns: string[];
  title_column: string | null;
  description_column: string | null;
  shape: "circle" | "square" | "triangle" | "star" | "cross";
  color: string;
  size: number;
}

/** The settings of a layer that can change after it is added. */
export interface LayerChanges {
  title: string;
  description: string | null;
  is_public: boolean;
  shape: NewLayer["shape"];
  color: string;
  size: number;
}

/** What an admin sends, along with a CSV file, to add a source to a layer. */
export interface NewSource {
  /** The CSV column holding each shape as WKT text. */
  geometry: string | null;
  /** For point layers: the CSV columns holding the coordinates. */
  longitude: string | null;
  latitude: string | null;
  /** The CSV column holding each row's score. */
  metric: string | null;
  /** Layer column -> CSV column. */
  mapping: Record<string, string>;
}

/** A response with an error status, e.g. 401 when a sign-in token is no longer accepted. */
export class HttpError extends Error {
  constructor(
    url: string,
    public status: number,
  ) {
    super(`${url} returned ${status}`);
  }
}

/** GET a JSON response. Pass `token` for calls that need a signed-in user. */
async function getJson<T>(url: string, signal?: AbortSignal, token?: string): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(url, { signal, headers });
  if (!response.ok) throw new HttpError(url, response.status);
  return (await response.json()) as T;
}

export function fetchMe(token: string, signal?: AbortSignal): Promise<Me> {
  return getJson<Me>("/api/me", signal, token);
}

/** Copy the sign-in token into the session cookie, which the proxy checks before the
 * admin consoles (GeoServer's and Keycloak's). Call again with each renewed token. */
export async function startSession(token: string): Promise<void> {
  const url = "/api/auth/session";
  const response = await fetch(url, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new HttpError(url, response.status);
}

/** Remove the session cookie, on sign-out. */
export async function endSession(): Promise<void> {
  await fetch("/api/auth/session", { method: "DELETE" });
}

/** Send a change to the API as an admin. Throws with the API's own message on an error. */
async function send<T>(
  url: string,
  method: string,
  token: string,
  body?: FormData | object,
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    Authorization: `Bearer ${token}`,
  };
  const isForm = body instanceof FormData;
  if (body && !isForm) headers["Content-Type"] = "application/json";
  const response = await fetch(url, {
    method,
    headers,
    body: isForm ? body : body && JSON.stringify(body),
  });
  if (!response.ok) {
    const answer = await response.json().catch(() => null);
    // The API's message: one line, or a list of problems with the request's fields.
    const detail = answer?.detail;
    const message = Array.isArray(detail)
      ? detail.map((problem: { msg: string }) => problem.msg).join("; ")
      : typeof detail === "string"
        ? detail
        : null;
    throw new Error(message ?? `${url} returned ${response.status}`);
  }
  return (await response.json()) as T;
}

const MANAGED_LAYERS = "/api/admin/managed-layers";

/** Add a layer. The worker then creates its table and publishes it; watch its status. */
export function addLayer(token: string, settings: NewLayer): Promise<ManagedLayer> {
  return send<ManagedLayer>(MANAGED_LAYERS, "POST", token, settings);
}

/** Change a layer's title, description, access or style. The worker then re-publishes it. */
export function changeLayer(
  token: string,
  name: string,
  changes: LayerChanges,
): Promise<ManagedLayer> {
  return send<ManagedLayer>(`${MANAGED_LAYERS}/${encodeURIComponent(name)}`, "PATCH", token, changes);
}

/** Delete a layer and its data. It leaves the list when the worker is done. */
export function deleteLayer(token: string, name: string): Promise<ManagedLayer> {
  return send<ManagedLayer>(`${MANAGED_LAYERS}/${encodeURIComponent(name)}`, "DELETE", token);
}

/** Add a CSV file to a layer. The worker then loads it; watch the source's status. */
export function addSource(
  token: string,
  layer: string,
  settings: NewSource,
  file: File,
): Promise<ManagedSource> {
  const body = new FormData();
  body.append("settings", JSON.stringify(settings));
  body.append("file", file);
  const url = `${MANAGED_LAYERS}/${encodeURIComponent(layer)}/sources`;
  return send<ManagedSource>(url, "POST", token, body);
}

/** Delete one of a layer's sources and the rows that came from it. */
export function deleteSource(token: string, layer: string, id: number): Promise<ManagedSource> {
  const url = `${MANAGED_LAYERS}/${encodeURIComponent(layer)}/sources/${id}`;
  return send<ManagedSource>(url, "DELETE", token);
}

export function fetchAdminLayers(token: string, signal?: AbortSignal): Promise<ManagedLayer[]> {
  return getJson<ManagedLayer[]>("/api/admin/managed-layers", signal, token);
}

/** Public layers, plus private ones when a signed-in user's `token` is passed. */
export function fetchLayers(token: string | null, signal?: AbortSignal): Promise<Layer[]> {
  return getJson<Layer[]>("/api/layers", signal, token ?? undefined);
}

/** Features at a location: inside it, or within `radiusM` of it. */
export function fetchFeaturesAt(
  lon: number,
  lat: number,
  radiusM: number,
  layers: string[],
  token: string | null,
  signal?: AbortSignal,
): Promise<FeatureCollection> {
  const params = new URLSearchParams({
    lon: lon.toFixed(6),
    lat: lat.toFixed(6),
    radius_m: radiusM.toFixed(1),
    limit: "6",
  });
  for (const layer of layers) params.append("layers", layer);
  return getJson<FeatureCollection>(`/api/features?${params}`, signal, token ?? undefined);
}

/** Places matching an address or place name, best first. */
export function fetchGeocode(query: string, signal?: AbortSignal): Promise<GeocodeResult[]> {
  return getJson<GeocodeResult[]>(`/api/geocode?${new URLSearchParams({ q: query })}`, signal);
}

/** The WMS address to give a desktop GIS tool (QGIS, ArcGIS): the full public address of
 * this site's /geoserver, since the tool is not running on this page. */
export const WMS_URL: string =
  import.meta.env.VITE_WMS_URL ?? "https://localhost/geoserver/healthgps/wms";

/** WMS tile URL template for a MapLibre raster source. */
export function wmsTileUrl(wmsLayer: string): string {
  const params = new URLSearchParams({
    service: "WMS",
    version: "1.1.1",
    request: "GetMap",
    layers: wmsLayer,
    styles: "",
    format: "image/png",
    transparent: "true",
    srs: "EPSG:3857",
    width: "512",
    height: "512",
  });
  // MapLibre substitutes the bbox token itself, so it must not be URL-encoded.
  return `/geoserver/wms?${params}&bbox={bbox-epsg-3857}`;
}

/** Legend image drawn by GeoServer from the layer's style, so colours are defined once. */
export function legendUrl(wmsLayer: string): string {
  const params = new URLSearchParams({
    service: "WMS",
    version: "1.1.1",
    request: "GetLegendGraphic",
    format: "image/png",
    layer: wmsLayer,
    width: "16",
    height: "16",
    legend_options: "forceLabels:off",
    transparent: "true",
  });
  return `/geoserver/wms?${params}`;
}

/**
 * The legend image of a private layer. GeoServer only gives it to a signed-in user, and an
 * <img> tag cannot send a token, so fetch it and return a local address for the image.
 * Call URL.revokeObjectURL on the result when done with it.
 */
export async function fetchPrivateLegend(
  wmsLayer: string,
  token: string,
  signal?: AbortSignal,
): Promise<string> {
  const response = await fetch(legendUrl(wmsLayer), {
    signal,
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`legend for ${wmsLayer} returned ${response.status}`);
  return URL.createObjectURL(await response.blob());
}

/** Where GeoServer serves all of a layer's rows as a CSV file (over WFS). */
export function downloadUrl(wmsLayer: string): string {
  const params = new URLSearchParams({
    service: "WFS",
    version: "2.0.0",
    request: "GetFeature",
    typeNames: wmsLayer,
    outputFormat: "csv",
    // Asked for by this name, shapes come out as longitude then latitude. Left out,
    // WFS 2 writes latitude first.
    srsName: "EPSG:4326",
  });
  return `/geoserver/ows?${params}`;
}

/**
 * The CSV file of a private layer. A link cannot send a token, so fetch the file and
 * return a local address for it. Call URL.revokeObjectURL on the result when done with it.
 */
export async function fetchPrivateDownload(wmsLayer: string, token: string): Promise<string> {
  const response = await fetch(downloadUrl(wmsLayer), {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`download of ${wmsLayer} returned ${response.status}`);
  return URL.createObjectURL(await response.blob());
}
