import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { searchShareUsers, sharePlan } from "../../lib/releasePlan/planApi";
import type { ShareUser } from "../../lib/releasePlan/planTypes";
import { errorMessages, useToast } from "../Toast";
import { useDialog } from "../useDialog";

/** How long after the last keystroke the user search is sent. */
export const SEARCH_DELAY_MS = 300;
/** Shortest text (trimmed) that is searched. */
export const SEARCH_MIN_LENGTH = 2;

/** The plan being shared. */
interface SharedPlan {
  id: number;
  name: string;
}

/** Outcome of the search for `term`; kept with it so an older answer is never shown for newer text. */
type SearchResult = { term: string; items: ShareUser[] } | { term: string; errors: string[] };

const buttonClass =
  "rounded border border-line-bold px-4 py-2 text-sm font-medium text-fg-soft hover:bg-surface-raised focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)]";

/**
 * "Share release plan" dialog, open while `plan` is not `null`: search for users
 * by name or email, select them and give them read-only access. It starts empty
 * every time it opens, closes with a toast when the plan was shared and stays
 * open with the selection and the server's messages when it wasn't.
 */
export function SharePlanModal({ plan, onClose }: { plan: SharedPlan | null; onClose: () => void }) {
  return plan ? <ShareDialog key={plan.id} plan={plan} onClose={onClose} /> : null;
}

function ShareDialog({ plan, onClose }: { plan: SharedPlan; onClose: () => void }) {
  const { showInfo } = useToast();
  const titleId = useId();
  const descriptionId = useId();
  const inputId = useId();
  const listId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  useDialog({ open: true, onClose, dialogRef, initialFocusRef: inputRef });

  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [selected, setSelected] = useState<ShareUser[]>([]);
  const [sharing, setSharing] = useState(false);
  const [shareErrors, setShareErrors] = useState<string[]>([]);
  const request = useRef<AbortController | null>(null);

  const term = query.trim();

  useEffect(() => {
    if (term.length < SEARCH_MIN_LENGTH) {
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchShareUsers(plan.id, term, controller.signal).then(
        ({ items }) => {
          if (!controller.signal.aborted) {
            setResult({ term, items });
          }
        },
        (exc: unknown) => {
          if (!controller.signal.aborted) {
            setResult({ term, errors: errorMessages(exc) });
          }
        },
      );
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [plan.id, term]);

  useEffect(() => () => request.current?.abort(), []);

  const current = result?.term === term ? result : null;
  const suggestions = current && "items" in current ? current.items.filter((user) => !selected.some((s) => s.id === user.id)) : [];
  const panelOpen = term.length >= SEARCH_MIN_LENGTH && !dismissed && !sharing;
  const listOpen = panelOpen && suggestions.length > 0;
  const active = listOpen ? Math.min(activeIndex, suggestions.length - 1) : -1;
  const optionId = (index: number) => `${listId}-${index}`;
  const activeId = active >= 0 ? optionId(active) : undefined;

  useEffect(() => {
    if (activeId) {
      document.getElementById(activeId)?.scrollIntoView?.({ block: "nearest" });
    }
  }, [activeId]);

  const choose = (user: ShareUser) => {
    setSelected((users) => [...users, user]);
    setQuery("");
    setResult(null);
    setActiveIndex(0);
    inputRef.current?.focus();
  };

  const remove = (id: number) => {
    setSelected((users) => users.filter((user) => user.id !== id));
    inputRef.current?.focus();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      if (panelOpen) {
        // Only the panel closes: the dialog ignores an Esc that was already handled.
        event.preventDefault();
        setDismissed(true);
      }
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!panelOpen) {
        setDismissed(false);
      } else if (suggestions.length > 0) {
        const step = event.key === "ArrowDown" ? 1 : -1;
        setActiveIndex((active + step + suggestions.length) % suggestions.length);
      }
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      choose(suggestions[active]);
    }
  };

  const share = async () => {
    if (request.current || selected.length === 0) {
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setSharing(true);
    setShareErrors([]);
    try {
      const { items } = await sharePlan(plan.id, { userIds: selected.map((user) => user.id), access: "read" }, controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      showInfo(`Plan shared with ${items.length} user(s): ${plan.name}`);
      onClose();
    } catch (exc) {
      if (controller.signal.aborted) {
        return;
      }
      request.current = null;
      setSharing(false);
      setShareErrors(errorMessages(exc));
    }
  };

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/70" data-testid="share-dialog-backdrop" onClick={onClose} />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        className="relative w-full max-w-md rounded-lg border border-line-strong bg-surface text-fg shadow-xl"
      >
        <div className="border-b border-line px-6 py-4">
          <h2 id={titleId} className="text-lg font-semibold">
            Share release plan
          </h2>
          <p id={descriptionId} className="mt-1 break-words text-sm text-fg-muted">
            The people you add can view <b>{plan.name}</b> but not change it.
          </p>
        </div>
        <div className="px-6 py-5">
          <label htmlFor={inputId} className="block text-sm font-medium text-fg-soft">
            Search users
          </label>
          <div className="relative mt-1">
            <input
              ref={inputRef}
              id={inputId}
              type="text"
              role="combobox"
              aria-autocomplete="list"
              aria-expanded={listOpen}
              aria-controls={listOpen ? listId : undefined}
              aria-activedescendant={activeId}
              autoComplete="off"
              placeholder="Name or email"
              value={query}
              readOnly={sharing}
              onChange={(event) => {
                setQuery(event.target.value);
                setDismissed(false);
                setActiveIndex(0);
              }}
              onFocus={() => setDismissed(false)}
              onBlur={() => setDismissed(true)}
              onKeyDown={onKeyDown}
              className="w-full rounded border border-line-bold bg-surface px-3 py-2 text-sm text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)]"
            />
            {panelOpen && (
              // Keeps the focus in the search field while the panel is clicked or scrolled.
              <div
                className="absolute left-0 right-0 top-full z-10 mt-1 max-h-60 overflow-auto rounded border border-line-strong bg-surface-raised shadow-lg"
                onMouseDown={(event) => event.preventDefault()}
              >
                {listOpen ? (
                  <ul id={listId} role="listbox" aria-label="Suggested users">
                    {suggestions.map((user, index) => (
                      <li
                        key={user.id}
                        id={optionId(index)}
                        role="option"
                        aria-selected={index === active}
                        onClick={() => choose(user)}
                        onMouseMove={() => setActiveIndex(index)}
                        className={`cursor-pointer px-3 py-2 ${index === active ? "bg-surface-strong" : ""}`}
                      >
                        <span className="block break-words text-sm">{user.name}</span>
                        <span className="block break-all text-xs text-fg-muted">{user.email}</span>
                      </li>
                    ))}
                  </ul>
                ) : current && "errors" in current ? (
                  <div role="alert" className="px-3 py-2 text-sm text-danger">
                    {current.errors.map((message) => (
                      <p key={message}>{message}</p>
                    ))}
                  </div>
                ) : (
                  <p role="status" className="px-3 py-2 text-sm text-fg-muted">
                    {current ? "No users found" : "Searching…"}
                  </p>
                )}
              </div>
            )}
          </div>
          {selected.length > 0 && (
            <ul aria-label="Selected users" className="mt-4 max-h-48 space-y-2 overflow-auto">
              {selected.map((user) => (
                <li key={user.id} className="flex items-center gap-3 rounded border border-line px-3 py-2">
                  <span className="min-w-0 flex-1">
                    <span className="block break-words text-sm">{user.name}</span>
                    <span className="block break-all text-xs text-fg-muted">{user.email}</span>
                  </span>
                  <button
                    type="button"
                    aria-label={`Remove ${user.name}`}
                    title="Remove"
                    disabled={sharing}
                    onClick={() => remove(user.id)}
                    className="rounded px-2 py-1 text-fg-muted hover:bg-surface-raised hover:text-fg disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)]"
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          )}
          {shareErrors.length > 0 && (
            <div role="alert" className="mt-4 text-sm text-danger">
              {shareErrors.map((message) => (
                <p key={message}>{message}</p>
              ))}
            </div>
          )}
        </div>
        <div className="flex justify-end gap-3 border-t border-line px-6 py-4">
          <button type="button" onClick={onClose} className={buttonClass}>
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void share()}
            disabled={selected.length === 0 || sharing}
            className="rounded px-4 py-2 text-sm font-medium text-white hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)] focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            style={{ backgroundColor: "var(--cm-light-blue)" }}
          >
            {sharing ? "Sharing…" : "Share"}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
