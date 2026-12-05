// Small controls shared by the Layers page's forms.

/** An on/off switch with its current state written beside it. */
export function Toggle({
  checked,
  onChange,
  on,
  off,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  on: string;
  off: string;
}) {
  return (
    <label className="toggle">
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="toggle-track" aria-hidden="true" />
      <span>{checked ? on : off}</span>
    </label>
  );
}

/** A trashcan. Its label appears beside it on hover or keyboard focus. Callers ask for
 * confirmation before deleting anything. */
export function DeleteButton({
  label,
  small = false,
  disabled = false,
  onClick,
}: {
  label: string;
  small?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={small ? "delete-button delete-button-small" : "delete-button"}
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
    >
      <span className="delete-button-label">{label}</span>
      <i className="bi bi-trash" aria-hidden="true" />
    </button>
  );
}

/** Names shown as tags. With `onRemove`, each tag has an × that removes it. */
export function Tags({ names, onRemove }: { names: string[]; onRemove?: (name: string) => void }) {
  return (
    <>
      {names.map((name) => (
        <span key={name} className="tag">
          {name}
          {onRemove && (
            <button type="button" aria-label={`Remove ${name}`} onClick={() => onRemove(name)}>
              <i className="bi bi-x" aria-hidden="true" />
            </button>
          )}
        </span>
      ))}
    </>
  );
}
