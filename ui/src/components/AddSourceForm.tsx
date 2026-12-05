import { type ChangeEvent, type FormEvent, useState } from "react";

import { type ManagedLayer, type NewSource, addSource } from "../api";
import { headerColumns, plainName } from "../csv";

function guess(columns: string[], pattern: RegExp): string {
  return columns.find((column) => pattern.test(column)) ?? "";
}

/** The Layers page's form for adding a CSV file to a layer: choose the file, then say
 * which of its columns fill the layer's columns. */
export default function AddSourceForm({
  token,
  layer,
  onAdded,
  onCancel,
}: {
  token: string;
  layer: ManagedLayer;
  onAdded: () => void;
  onCancel: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  // The file's own column names, read from its first line.
  const [csvColumns, setCsvColumns] = useState<string[]>([]);
  const [longitude, setLongitude] = useState("");
  const [latitude, setLatitude] = useState("");
  const [geometry, setGeometry] = useState("");
  const [metric, setMetric] = useState("");
  // Layer column -> CSV column ("" for none).
  const [mapping, setMapping] = useState<Record<string, string>>({});

  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isPoints = layer.geometry_type === "point";

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] ?? null;
    setFile(chosen);
    setError(null);
    if (!chosen) {
      setCsvColumns([]);
      return;
    }
    // The first line is enough to learn the column names.
    const found = headerColumns(await chosen.slice(0, 256 * 1024).text());
    setCsvColumns(found);
    setLongitude(guess(found, /^(lon|lng|long|longitude|x)$/i));
    setLatitude(guess(found, /^(lat|latitude|y)$/i));
    setGeometry(guess(found, /^(wkt|geom|geometry|shape)$/i));
    setMetric("");
    // Start each layer column on the CSV column of the same name, if there is one.
    setMapping(
      Object.fromEntries(
        layer.columns.map((column) => [
          column,
          found.find((csvColumn) => plainName(csvColumn) === column) ?? "",
        ]),
      ),
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    const settings: NewSource = {
      geometry: isPoints ? null : geometry || null,
      longitude: isPoints ? longitude || null : null,
      latitude: isPoints ? latitude || null : null,
      metric: metric || null,
      mapping: Object.fromEntries(Object.entries(mapping).filter(([, csvColumn]) => csvColumn)),
    };
    setSending(true);
    setError(null);
    try {
      await addSource(token, layer.name, settings, file);
      onAdded();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSending(false);
    }
  }

  const options = csvColumns.map((column) => (
    <option key={column} value={column}>
      {column}
    </option>
  ));

  return (
    <form className="form form-inline" onSubmit={submit}>
      <label className="field">
        <span>CSV file</span>
        <input type="file" accept=".csv,text/csv" onChange={chooseFile} required />
      </label>

      {csvColumns.length > 0 && (
        <>
          <div className="field-row">
            {isPoints ? (
              <>
                <label className="field">
                  <span>Longitude column</span>
                  <select
                    value={longitude}
                    onChange={(event) => setLongitude(event.target.value)}
                    required
                  >
                    <option value="">Choose…</option>
                    {options}
                  </select>
                </label>
                <label className="field">
                  <span>Latitude column</span>
                  <select
                    value={latitude}
                    onChange={(event) => setLatitude(event.target.value)}
                    required
                  >
                    <option value="">Choose…</option>
                    {options}
                  </select>
                </label>
              </>
            ) : (
              <label className="field">
                <span>Shape column</span>
                <select
                  value={geometry}
                  onChange={(event) => setGeometry(event.target.value)}
                  required
                >
                  <option value="">Choose…</option>
                  {options}
                </select>
                <small>Each shape as WKT text, in longitude and latitude.</small>
              </label>
            )}
            <label className="field">
              <span>Metric column</span>
              <select value={metric} onChange={(event) => setMetric(event.target.value)}>
                <option value="">None</option>
                {options}
              </select>
              <small>A number per row.</small>
            </label>
          </div>

          {layer.columns.length > 0 && (
            <fieldset className="field">
              <legend>Which of the file's columns fills each of the layer's columns</legend>
              <div className="field-row">
                {layer.columns.map((column) => (
                  <label key={column} className="field">
                    <span>{column}</span>
                    <select
                      value={mapping[column] ?? ""}
                      onChange={(event) =>
                        setMapping((current) => ({ ...current, [column]: event.target.value }))
                      }
                    >
                      <option value="">Leave empty</option>
                      {options}
                    </select>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
        </>
      )}

      {error && <p className="layer-error">{error}</p>}
      <div className="form-buttons">
        <button type="submit" className="button button-primary" disabled={!file || sending}>
          {sending ? "Uploading…" : "Add source"}
        </button>
        <button type="button" className="button" onClick={onCancel} disabled={sending}>
          Cancel
        </button>
      </div>
    </form>
  );
}
