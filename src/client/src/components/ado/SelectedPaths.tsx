import { useId, type MouseEvent } from "react";
import { TrashIcon } from "../icons/TrashIcon";

/**
 * The "Selected paths" list of a multi-path {@link AdoConnectModal}: a count, a
 * remove button per path, "Remove all" and the limit message once `max` is
 * reached. Removing the focused entry moves focus to a neighbouring one, or
 * calls `onEmptied` when none is left.
 */
export function SelectedPaths({
  paths,
  max,
  disabled,
  onChange,
  onEmptied,
}: {
  paths: readonly string[];
  max: number;
  disabled: boolean;
  onChange: (paths: string[]) => void;
  /** Called before the list empties, so the caller can move focus elsewhere. */
  onEmptied: () => void;
}) {
  const headingId = useId();
  const buttonClass =
    "shrink-0 rounded border border-line-bold px-2 py-1 text-xs font-medium text-fg-soft hover:bg-surface-raised disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)]";

  const remove = (event: MouseEvent<HTMLButtonElement>, path: string) => {
    const buttons = [...(event.currentTarget.closest("ul")?.querySelectorAll("button") ?? [])];
    const index = buttons.indexOf(event.currentTarget);
    const neighbour = buttons[index + 1] ?? buttons[index - 1];
    if (neighbour) {
      neighbour.focus();
    } else {
      onEmptied();
    }
    onChange(paths.filter((entry) => entry !== path));
  };

  return (
    <div role="group" aria-labelledby={headingId} className="min-w-0 space-y-2">
      <div className="flex items-center justify-between gap-3">
        <h3 id={headingId} className="font-medium text-fg-soft">
          Selected paths
        </h3>
        <p className="text-xs text-fg-subtle">
          {paths.length} of {max}
        </p>
      </div>
      {paths.length === 0 ? (
        <p className="text-fg-subtle">No paths added yet.</p>
      ) : (
        <ul aria-labelledby={headingId} className="max-h-64 overflow-auto rounded border border-line-strong bg-canvas">
          {paths.map((path) => (
            <li key={path} className="flex items-center justify-between gap-2 border-b border-line px-2 py-1 last:border-b-0">
              <span className="min-w-0 break-all text-fg-soft">{path}</span>
              <button type="button" aria-label={`Remove ${path}`} disabled={disabled} onClick={(event) => remove(event, path)} title={`Remove ${path}`} className={buttonClass}>
                <TrashIcon className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <button
        type="button"
        disabled={disabled || paths.length === 0}
        onClick={() => {
          onEmptied();
          onChange([]);
        }}
        className={buttonClass}
      >
        Remove all
      </button>
      <p role="status" className="text-xs text-fg-muted">
        {paths.length >= max ? `At most ${max} paths can be selected.` : ""}
      </p>
    </div>
  );
}
