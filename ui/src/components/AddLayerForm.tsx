import { type ClipboardEvent, type FormEvent, type KeyboardEvent, useState } from "react";

import { type NewLayer, addLayer } from "../api";
import { plainName } from "../csv";
import { Tags, Toggle } from "./controls";

const SHAPES: NewLayer["shape"][] = ["circle", "square", "triangle", "star", "cross"];

/** The Layers page's form for adding a layer: what it holds and how it is drawn. Its
 * data is added afterwards, as sources. */
export default function AddLayerForm({ token, onAdded }: { token: string; onAdded: () => void }) {
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [isPublic, setIsPublic] = useState(true);
  const [geometryType, setGeometryType] = useState<NewLayer["geometry_type"]>("point");
  const [columns, setColumns] = useState<string[]>([]);
  // What is being typed into the columns box, not yet made into tags.
  const [columnsText, setColumnsText] = useState("");
  const [titleColumn, setTitleColumn] = useState("");
  const [descriptionColumn, setDescriptionColumn] = useState("");
  const [shape, setShape] = useState<NewLayer["shape"]>("circle");
  const [color, setColor] = useState("#1f77b4");
  const [size, setSize] = useState(7);

  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** Turn text separated by commas into column tags, skipping any already there. */
  function addColumns(text: string) {
    const names = text
      .split(",")
      .map((name) => name.trim())
      .filter((name) => name !== "")
      .map(plainName);
    setColumns((current) => [...new Set([...current, ...names])]);
    setColumnsText("");
  }

  function onColumnsKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      addColumns(columnsText);
    } else if (event.key === "Backspace" && columnsText === "") {
      setColumns((current) => current.slice(0, -1));
    }
  }

  function onColumnsPaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData("text");
    if (!pasted.includes(",")) return;
    event.preventDefault();
    addColumns(columnsText + pasted);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const settings: NewLayer = {
      name,
      title,
      description: description || null,
      is_public: isPublic,
      geometry_type: geometryType,
      columns,
      title_column: columns.includes(titleColumn) ? titleColumn : null,
      description_column: columns.includes(descriptionColumn) ? descriptionColumn : null,
      shape,
      color,
      size,
    };
    setSending(true);
    setError(null);
    try {
      await addLayer(token, settings);
      setName("");
      setTitle("");
      setDescription("");
      setColumns([]);
      setColumnsText("");
      onAdded();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSending(false);
    }
  }

  const columnOptions = columns.map((column) => (
    <option key={column} value={column}>
      {column}
    </option>
  ));

  return (
    <form className="form" onSubmit={submit}>
      <h2>Add a layer</h2>
      <p className="note">
        Say what the layer holds and how it is drawn. You add its data afterwards, one CSV
        file at a time.
      </p>

      <div className="field-row">
        <label className="field">
          <span>Title</span>
          <input
            value={title}
            onChange={(event) => {
              // Until a name is typed, suggest one from the title.
              if (name === plainName(title) || name === "") setName(plainName(event.target.value));
              setTitle(event.target.value);
            }}
            required
          />
          <small>The label shown on the map.</small>
        </label>
        <label className="field">
          <span>Name</span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            pattern="[a-z][a-z0-9_]{0,49}"
            title="Lowercase letters, digits and underscores, starting with a letter"
            required
          />
          <small>Also the table name. Lowercase letters, digits and underscores.</small>
        </label>
      </div>

      <label className="field">
        <span>Description</span>
        <input value={description} onChange={(event) => setDescription(event.target.value)} />
      </label>

      <div className="field">
        <span>Access</span>
        <Toggle checked={isPublic} onChange={setIsPublic} on="Public" off="Private" />
        <small>A private layer is shown only to signed-in users.</small>
      </div>

      <div className="field-row">
        <label className="field">
          <span>Geometry type</span>
          <select
            value={geometryType}
            onChange={(event) => setGeometryType(event.target.value as NewLayer["geometry_type"])}
          >
            <option value="point">Points</option>
            <option value="line">Lines</option>
            <option value="polygon">Polygons</option>
          </select>
        </label>
        <div className="field field-wide">
          <span>Columns</span>
          <div className="tag-input">
            <Tags
              names={columns}
              onRemove={(name) => setColumns((current) => current.filter((c) => c !== name))}
            />
            <input
              value={columnsText}
              onChange={(event) => setColumnsText(event.target.value)}
              onKeyDown={onColumnsKeyDown}
              onPaste={onColumnsPaste}
              onBlur={() => addColumns(columnsText)}
              aria-label="Columns"
              placeholder={columns.length === 0 ? "name, address, zip_code" : ""}
            />
          </div>
          <small>
            What to keep about each feature. Type names separated by commas. These cannot be
            changed later. Every layer also has a metric (a number) without listing it here.
          </small>
        </div>
      </div>

      <div className="field-row">
        <label className="field">
          <span>Title of a feature</span>
          <select value={titleColumn} onChange={(event) => setTitleColumn(event.target.value)}>
            <option value="">None</option>
            {columnOptions}
          </select>
          <small>Shown when a feature is clicked.</small>
        </label>
        <label className="field">
          <span>Description of a feature</span>
          <select
            value={descriptionColumn}
            onChange={(event) => setDescriptionColumn(event.target.value)}
          >
            <option value="">None</option>
            {columnOptions}
          </select>
        </label>
      </div>

      <div className="field-row">
        {geometryType === "point" && (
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
        {geometryType !== "polygon" && (
          <label className="field">
            <span>{geometryType === "point" ? "Size" : "Line width"}</span>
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

      {error && <p className="layer-error">{error}</p>}
      <button type="submit" className="button button-primary" disabled={sending}>
        {sending ? "Adding…" : "Add layer"}
      </button>
    </form>
  );
}
