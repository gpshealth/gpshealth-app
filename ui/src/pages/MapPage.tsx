import { Map as MapLibreMap, Marker, NavigationControl, Popup, ScaleControl } from "maplibre-gl";
import { type FormEvent, useEffect, useRef, useState } from "react";

import {
  type Feature,
  type GeocodeResult,
  type Layer,
  WMS_URL,
  downloadUrl,
  fetchFeaturesAt,
  fetchGeocode,
  fetchLayers,
  fetchPrivateDownload,
  fetchPrivateLegend,
  legendUrl,
  wmsTileUrl,
} from "../api";
import { useCurrentUser } from "../auth";

const BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
const INITIAL_VIEW = { center: [-96, 38.5] as [number, number], zoom: 3.5 };
const CLICK_TOLERANCE_PX = 8;
const EARTH_CIRCUMFERENCE_M = 40_075_016.686;

/** Ground distance covered by one screen pixel at this latitude and zoom (512px tiles). */
function metersPerPixel(lat: number, zoom: number): number {
  return (EARTH_CIRCUMFERENCE_M * Math.cos((lat * Math.PI) / 180)) / (512 * 2 ** zoom);
}

function popupContent(features: Feature[]): HTMLElement {
  // Built with DOM nodes, not HTML strings, so source data can never inject markup.
  const root = document.createElement("div");
  root.className = "popup";
  for (const { properties } of features) {
    const item = document.createElement("div");
    item.className = "popup-item";

    const title = document.createElement("strong");
    title.textContent = properties.title ?? "(untitled)";
    item.append(title);

    const type = document.createElement("div");
    type.className = "popup-type";
    type.textContent = properties.type;
    item.append(type);

    if (properties.description) {
      const description = document.createElement("div");
      description.textContent = properties.description;
      item.append(description);
    }
    root.append(item);
  }
  return root;
}

/** A layer's legend swatch. A private layer's image has to be fetched with the token. */
function Legend({ layer, token }: { layer: Layer; token: string | null }) {
  const [privateSrc, setPrivateSrc] = useState<string | null>(null);

  useEffect(() => {
    if (layer.is_public || !token) return;
    const controller = new AbortController();
    let address: string | null = null;
    fetchPrivateLegend(layer.wms_layer, token, controller.signal)
      .then((result) => {
        address = result;
        setPrivateSrc(result);
      })
      .catch((cause: Error) => {
        if (cause.name !== "AbortError") console.error(cause);
      });
    return () => {
      controller.abort();
      if (address) URL.revokeObjectURL(address);
    };
    // The token is left out on purpose: it is renewed every few minutes, and the image
    // does not change when it is.
  }, [layer.wms_layer, layer.is_public, token === null]);

  const src = layer.is_public ? legendUrl(layer.wms_layer) : privateSrc;
  if (!src) return <span className="layer-legend-empty" />;
  return <img src={src} alt="" width={16} height={16} />;
}

/** Copies the WMS address, for pasting into a desktop GIS tool. */
function CopyWmsUrl() {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(WMS_URL);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (cause) {
      // The browser only allows copying on https pages and on localhost.
      console.error(cause);
      window.alert("Could not copy the address. Select it and copy it by hand.");
    }
  }

  const label = copied ? "Copied" : "Copy WMS address";
  return (
    <button type="button" className="copy-button" title={label} aria-label={label} onClick={copy}>
      <i className={copied ? "bi bi-check-lg" : "bi bi-copy"} aria-hidden="true" />
    </button>
  );
}

/** Downloads a layer's rows as a CSV file. Shown to signed-in users only. */
function Download({ layer, token }: { layer: Layer; token: string }) {
  const [fetching, setFetching] = useState(false);
  const label = `Download ${layer.title} as CSV`;

  // The browser can fetch a public layer's file itself, straight to disk.
  if (layer.is_public) {
    return (
      <a
        className="layer-download"
        href={downloadUrl(layer.wms_layer)}
        download={`${layer.name}.csv`}
        title={label}
        aria-label={label}
      >
        <i className="bi bi-download" aria-hidden="true" />
      </a>
    );
  }

  // A private layer's file has to be fetched with the token, then handed to the browser
  // to save.
  async function download() {
    setFetching(true);
    try {
      const address = await fetchPrivateDownload(layer.wms_layer, token);
      const link = document.createElement("a");
      link.href = address;
      link.download = `${layer.name}.csv`;
      link.click();
      // Not at once: the browser may not have started saving the file yet.
      setTimeout(() => URL.revokeObjectURL(address), 60_000);
    } catch (cause) {
      console.error(cause);
      window.alert(`Could not download ${layer.title}.`);
    } finally {
      setFetching(false);
    }
  }

  return (
    <button
      type="button"
      className="layer-download"
      title={fetching ? "Downloading…" : label}
      aria-label={label}
      disabled={fetching}
      onClick={download}
    >
      <i className={fetching ? "bi bi-hourglass-split" : "bi bi-download"} aria-hidden="true" />
    </button>
  );
}

/** Address search: finds a place, moves the map to it and marks it. */
function AddressSearch({ map }: { map: MapLibreMap | null }) {
  const markerRef = useRef<Marker | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GeocodeResult[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);

  useEffect(
    () => () => {
      requestRef.current?.abort();
      markerRef.current?.remove();
    },
    [],
  );

  function goTo(place: GeocodeResult) {
    if (!map) return;
    markerRef.current?.remove();
    markerRef.current = new Marker().setLngLat([place.lon, place.lat]).addTo(map);
    if (place.bbox) {
      map.fitBounds(
        [
          [place.bbox[0], place.bbox[1]],
          [place.bbox[2], place.bbox[3]],
        ],
        { padding: 60, maxZoom: 16 },
      );
    } else {
      map.flyTo({ center: [place.lon, place.lat], zoom: 14 });
    }
    setResults([]);
  }

  function clear() {
    requestRef.current?.abort();
    markerRef.current?.remove();
    markerRef.current = null;
    setQuery("");
    setResults([]);
    setMessage(null);
    setSearching(false);
  }

  async function search(event: FormEvent) {
    event.preventDefault();
    const text = query.trim();
    if (text.length < 3) {
      setMessage("Type at least 3 characters.");
      return;
    }
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setSearching(true);
    setMessage(null);
    setResults([]);
    try {
      const found = await fetchGeocode(text, controller.signal);
      if (found.length === 0) setMessage("No place found.");
      else if (found.length === 1) goTo(found[0]);
      else setResults(found);
    } catch (cause) {
      if ((cause as Error).name === "AbortError") return;
      console.error(cause);
      setMessage("The address search is not available right now.");
    } finally {
      if (requestRef.current === controller) setSearching(false);
    }
  }

  return (
    <div className="address-search">
      <form role="search" onSubmit={search}>
        <i className="bi bi-search" aria-hidden="true" />
        <input
          type="search"
          value={query}
          placeholder="Search for an address"
          aria-label="Search for an address"
          maxLength={200}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => event.key === "Escape" && clear()}
        />
        {query && (
          <button type="button" aria-label="Clear search" title="Clear search" onClick={clear}>
            <i className="bi bi-x-lg" aria-hidden="true" />
          </button>
        )}
      </form>
      {searching && <p className="address-search-note">Searching…</p>}
      {message && <p className="address-search-note">{message}</p>}
      {results.length > 0 && (
        <ul className="address-search-results">
          {results.map((place) => (
            <li key={`${place.lon},${place.lat},${place.label}`}>
              <button type="button" onClick={() => goTo(place)}>
                {place.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function MapPage() {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const visibleRef = useRef<string[]>([]);
  // Read by the map's request and click handlers, which are set up once.
  const tokenRef = useRef<string | null>(null);
  const privateLayersRef = useRef<string[]>([]);
  const addedRef = useRef<string[]>([]);

  const { token } = useCurrentUser();
  tokenRef.current = token;
  const signedIn = token !== null;

  const [mapReady, setMapReady] = useState(false);
  // null until the API has answered.
  const [layers, setLayers] = useState<Layer[] | null>(null);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  // The layer list starts open when there are layers to show, and closed when there are
  // none. Once the user opens or closes it, their choice stays.
  const [layersChoice, setLayersChoice] = useState<boolean | null>(null);
  const layersOpen = layersChoice ?? (layers !== null && layers.length > 0);

  // Create the map once.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const map = new MapLibreMap({
      container,
      style: BASEMAP_STYLE,
      ...INITIAL_VIEW,
      // Tiles of a private layer need the sign-in token. It is added only to those
      // requests, so it never goes to the basemap's server.
      transformRequest: (url) => {
        const token = tokenRef.current;
        const isPrivate = privateLayersRef.current.some((name) =>
          url.includes(`layers=${encodeURIComponent(name)}&`),
        );
        if (!token || !isPrivate) return { url };
        return { url, headers: { Authorization: `Bearer ${token}` } };
      },
    });
    map.addControl(new NavigationControl(), "top-left");
    map.addControl(new ScaleControl(), "bottom-left");
    map.on("load", () => setMapReady(true));
    mapRef.current = map;

    // Keep the canvas matched to its container when the map is expanded or collapsed.
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(container);

    let pending: AbortController | null = null;
    map.on("click", async (event) => {
      const visible = visibleRef.current;
      if (visible.length === 0) return;
      pending?.abort();
      pending = new AbortController();
      const { lng, lat } = event.lngLat;
      const radius = metersPerPixel(lat, map.getZoom()) * CLICK_TOLERANCE_PX;
      try {
        const result = await fetchFeaturesAt(
          lng,
          lat,
          radius,
          visible,
          tokenRef.current,
          pending.signal,
        );
        if (result.features.length === 0) return;
        // Anchored at the click, which works for any geometry type.
        new Popup({ maxWidth: "320px" })
          .setLngLat(event.lngLat)
          .setDOMContent(popupContent(result.features))
          .addTo(map);
      } catch (cause) {
        if ((cause as Error).name !== "AbortError") console.error(cause);
      }
    });

    return () => {
      pending?.abort();
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []);

  // Ask the API which layers exist. Signed in, the list also has the private layers, so
  // ask again on sign-in and sign-out.
  useEffect(() => {
    const controller = new AbortController();
    fetchLayers(tokenRef.current, controller.signal)
      .then(setLayers)
      .catch((cause: Error) => {
        if (cause.name !== "AbortError") setError("Could not load map layers from the API.");
      });
    return () => controller.abort();
  }, [signedIn]);

  // Add each layer to the map as WMS tiles from GeoServer, and keep visibility in sync.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !layers) return;
    privateLayersRef.current = layers.filter((l) => !l.is_public).map((l) => l.wms_layer);
    // Take away layers that are no longer in the list (private ones, after sign-out).
    for (const name of addedRef.current) {
      if (!layers.some((layer) => layer.name === name) && map.getLayer(name)) {
        map.removeLayer(name);
        map.removeSource(name);
      }
    }
    addedRef.current = layers.map((layer) => layer.name);
    for (const layer of layers) {
      if (!map.getSource(layer.name)) {
        map.addSource(layer.name, {
          type: "raster",
          tiles: [wmsTileUrl(layer.wms_layer)],
          tileSize: 512,
        });
        map.addLayer({ id: layer.name, type: "raster", source: layer.name });
      }
      map.setLayoutProperty(layer.name, "visibility", hidden.has(layer.name) ? "none" : "visible");
    }
    visibleRef.current = layers.filter((layer) => !hidden.has(layer.name)).map((l) => l.name);
  }, [mapReady, layers, hidden]);

  // Escape collapses an expanded map.
  useEffect(() => {
    if (!expanded) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExpanded(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [expanded]);

  const toggleLayer = (name: string) =>
    setHidden((current) => {
      const next = new Set(current);
      if (!next.delete(name)) next.add(name);
      return next;
    });

  return (
    <div className="page">
      <h1>Map</h1>
      <p className="lead">
        Layers are served by GeoServer, accessible via WMS at <code>{WMS_URL}</code>
        <CopyWmsUrl />
      </p>

      <div className={expanded ? "map-frame map-frame-expanded" : "map-frame"}>
        <div ref={containerRef} className="map-canvas" />
        <AddressSearch map={mapReady ? mapRef.current : null} />

        <button
          type="button"
          className="map-expand"
          aria-pressed={expanded}
          aria-label={expanded ? "Collapse map" : "Expand map"}
          title={expanded ? "Collapse map" : "Expand map"}
          onClick={() => setExpanded((value) => !value)}
        >
          <i
            className={expanded ? "bi bi-arrows-angle-contract" : "bi bi-arrows-angle-expand"}
            aria-hidden="true"
          />
        </button>

        <section
          className={layersOpen ? "layer-panel" : "layer-panel layer-panel-collapsed"}
          aria-label="Layers"
        >
          {/* The layers icon shows or hides the list. */}
          <button
            type="button"
            className="layer-toggle"
            aria-expanded={layersOpen}
            aria-label={layersOpen ? "Hide layers" : "Show layers"}
            title={layersOpen ? "Hide layers" : "Show layers"}
            onClick={() => setLayersChoice(!layersOpen)}
          >
            <i className="bi bi-layers" aria-hidden="true" />
            {layersOpen && <span>Layers</span>}
          </button>
          {layersOpen && error && <p className="layer-error">{error}</p>}
          {layersOpen && !error && layers === null && <p className="layer-empty">Loading…</p>}
          {layersOpen && !error && layers?.length === 0 && <p className="layer-empty">None</p>}
          {layersOpen && layers?.map((layer) => (
            <div key={layer.name} className="layer-row">
              <label className="layer-row-label" title={layer.description ?? undefined}>
                <input
                  type="checkbox"
                  checked={!hidden.has(layer.name)}
                  onChange={() => toggleLayer(layer.name)}
                />
                <Legend layer={layer} token={token} />
                <span className="layer-name">
                  {layer.title}
                  {!layer.is_public && (
                    <i
                      className="bi bi-lock layer-private"
                      title="Private layer"
                      aria-label="Private"
                    />
                  )}
                </span>
                <span className="layer-count">{layer.feature_count.toLocaleString()}</span>
              </label>
              {token && <Download layer={layer} token={token} />}
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
