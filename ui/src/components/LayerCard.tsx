import { type FormEvent, useState } from "react";

import {
  type LayerChanges,
  type ManagedLayer,
  type ManagedSource,
  type NewLayer,
  changeLayer,
  deleteLayer,
  deleteSource,
} from "../api";
import AddSourceForm from "./AddSourceForm";
import { DeleteButton, Tags, Toggle } from "./controls";

const GEOMETRY_LABELS = { point: "Points", line: "Lines", polygon: "Polygons" };
const SHAPES: NewLayer["shape"][] = ["circle", "square", "triangle", "star", "cross"];
// How many column tags fit on the one line a closed card gives them.
const COLUMNS_SHOWN = 5;

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "never";
}

function Status({ status }: { status: string }) {
  return <span className={status.startsWith("failed") ? "status-failed" : undefined}>{status}</span>;
}

/** The part of an open card where the layer's changeable settings are edited. */
function EditLayer({
  token,
  layer,
  onSaved,
}: {
  token: string;
  layer: ManagedLayer;
  onSaved: () => void;
}) {
  const [title, setTitle] = useState(layer.title);
  const [description, setDescription] = useState(layer.description ?? "");
  const [isPublic, setIsPublic] = useState(layer.is_public);
  const [shape, setShape] = useState(layer.shape);
  const [color, setColor] = useState(layer.color);
  const [size, setSize] = useState(layer.size);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const changes: LayerChanges = {
      title,
      description: description || null,
      is_public: isPublic,
      shape,
      color,
      size,
    };
    setSending(true);
    setError(null);
    try {
      await changeLayer(token, layer.name, changes);
      onSaved();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <form className="form form-inline" onSubmit={submit}>
      <div className="field-row">
        <label className="field">
          <span>Title</span>
          <input value={title} onChange={(event) => setTitle(event.target.value)} required />
        </label>
        <label className="field">
          <span>Name</span>
          <input value={layer.name} disabled />
          <small>Also the table name, so it cannot be changed.</small>
        </label>
      </div>
      <label className="field">
        <span>Description</span>
        <input value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>
      <div className="field-row">
        <div className="field">
          <span>Access</span>
          <Toggle checked={isPublic} onChange={setIsPublic} on="Public" off="Private" />
        </div>
        {layer.geometry_type === "point" && (
          <label className="field">
            <span>Shape</span>
            <select
              value={shape}
              onChange={(event) => setShape(event.target.value as NewLayer["shape"])}
            >
              {SHAPES.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="field">
          <span>Color</span>
          <input type="color" value={color} onChange={(event) => setColor(event.target.value)} />
        </label>
        {layer.geometry_type !== "polygon" && (
          <label className="field">
            <span>{layer.geometry_type === "point" ? "Size" : "Line width"}</span>
            <input
              type="number"
              min={1}
              max={50}
              value={size}
              onChange={(event) => setSize(Number(event.target.value))}
            />
          </label>
        )}
      </div>
      <p className="note">
        The geometry type ({GEOMETRY_LABELS[layer.geometry_type].toLowerCase()}) and the columns
        cannot be changed.
      </p>
      {error && <p className="layer-error">{error}</p>}
      <button type="submit" className="button button-primary" disabled={sending}>
        {sending ? "Saving…" : "Save changes"}
      </button>
    </form>
  );
}

/** One layer on the Layers page. Closed, it is a summary. Opened, it also has a form for
 * the settings that can be changed, and its sources. */
export default function LayerCard({
  token,
  layer,
  onChanged,
  onError,
}: {
  token: string;
  layer: ManagedLayer;
  onChanged: () => void;
  onError: (message: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [addingSource, setAddingSource] = useState(false);
  const deleting = layer.status === "deleting";
  const hiddenColumns = open ? 0 : Math.max(layer.columns.length - COLUMNS_SHOWN, 0);
  const shownColumns = open ? layer.columns : layer.columns.slice(0, COLUMNS_SHOWN);
  const failedSources = layer.sources.filter((source) => source.status.startsWith("failed"));

  async function removeLayer() {
    if (!window.confirm(`Delete the layer "${layer.title}" and all its data?`)) return;
    try {
      await deleteLayer(token, layer.name);
      onChanged();
    } catch (cause) {
      onError((cause as Error).message);
    }
  }

  async function removeSource(source: ManagedSource) {
    if (!window.confirm("Delete this source and the rows that came from it?")) return;
    try {
      await deleteSource(token, layer.name, source.id);
      onChanged();
    } catch (cause) {
      onError((cause as Error).message);
    }
  }

  return (
    <section className="card">
      <header className="card-header">
        <button
          type="button"
          className="card-toggle"
          aria-expanded={open}
          title={open ? "Close" : "Open to change this layer"}
          onClick={() => setOpen((value) => !value)}
        >
          <i className={open ? "bi bi-chevron-down" : "bi bi-chevron-right"} aria-hidden="true" />
          <span className="swatch" style={{ background: layer.color }} />
          <span className="card-title">{layer.title}</span>
        </button>
        <DeleteButton label="Delete layer" disabled={deleting} onClick={removeLayer} />
      </header>

      <p className="note">
        {layer.name} · {layer.is_public ? "Public" : "Private"} ·{" "}
        {GEOMETRY_LABELS[layer.geometry_type]} · <Status status={layer.status} /> ·{" "}
        {(layer.row_count ?? 0).toLocaleString()} rows · {layer.sources.length}{" "}
        {layer.sources.length === 1 ? "source" : "sources"}
        {failedSources.length > 0 && (
          <span className="status-failed"> ({failedSources.length} failed)</span>
        )}
      </p>
      <div className={open ? "tag-line tag-line-open" : "tag-line"}>
        {layer.columns.length === 0 && <span className="note">No columns</span>}
        <Tags names={shownColumns} />
        {hiddenColumns > 0 && (
          <button type="button" className="tag tag-more" onClick={() => setOpen(true)}>
            + {hiddenColumns} more
          </button>
        )}
      </div>

      {/* Remade when the layer's settings change, so the form starts from the saved values. */}
      {open && (
        <EditLayer
          key={`${layer.title}|${layer.description}|${layer.is_public}|${layer.shape}|${layer.color}|${layer.size}`}
          token={token}
          layer={layer}
          onSaved={onChanged}
        />
      )}

      {open && layer.sources.length === 0 && (
        <p className="note">No data yet. Add a source to put features on the map.</p>
      )}
      {open && layer.sources.length > 0 && (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Source file</th>
                <th>Status</th>
                <th className="number">Rows</th>
                <th>Loaded</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {layer.sources.map((source) => (
                <tr key={source.id}>
                  <td>{source.csv}</td>
                  <td>
                    <Status status={source.status} />
                  </td>
                  <td className="number">{source.row_count?.toLocaleString() ?? "–"}</td>
                  <td>{formatTime(source.loaded_at)}</td>
                  <td className="table-action">
                    <DeleteButton
                      label="Delete source"
                      small
                      disabled={source.status === "deleting"}
                      onClick={() => removeSource(source)}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {open && addingSource && (
        <AddSourceForm
          token={token}
          layer={layer}
          onAdded={() => {
            setAddingSource(false);
            onChanged();
          }}
          onCancel={() => setAddingSource(false)}
        />
      )}
      {open && !addingSource && (
        <button
          type="button"
          className="button button-small"
          disabled={deleting}
          onClick={() => setAddingSource(true)}
        >
          Add a source
        </button>
      )}
    </section>
  );
}
