import { useCallback, useEffect, useState } from "react";
import { deleteConversation, getConversation, listConversations } from "../services/api.js";

/**
 * What it does: Lists saved study sessions in the sidebar, grouped by when they happened.
 * Parameters: sessionId (string), activeId (number|null), refreshKey (number),
 *   onOpen (function called with the full conversation), onAfterDelete (function).
 * Returns: JSX list of sessions.
 */
export function SessionList({ sessionId, activeId, refreshKey = 0, onOpen, onAfterDelete }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    if (!sessionId) {
      return;
    }
    try {
      setLoading(true);
      setError(null);
      setItems(await listConversations(sessionId));
    } catch (err) {
      setError(err.message || "Could not load your sessions.");
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const open = async (id) => {
    try {
      onOpen?.(await getConversation(id, sessionId));
    } catch (err) {
      setError(err.message || "Could not open that session.");
    }
  };

  const remove = async (id, event) => {
    event.stopPropagation();
    event.preventDefault();
    try {
      await deleteConversation(id, sessionId);
      setItems((prev) => prev.filter((c) => c.id !== id));
      if (id === activeId) {
        onAfterDelete?.();
      }
    } catch (err) {
      setError(err.message || "Could not delete that session.");
    }
  };

  // Grouped the way a student thinks about their week, not by raw timestamps.
  const groups = { Today: [], Yesterday: [], "This week": [], Earlier: [] };
  for (const item of items) {
    const date = new Date(`${item.updated_at}Z`);
    const days = Number.isNaN(date.getTime())
      ? 99
      : Math.floor((Date.now() - date.getTime()) / 86400000);
    const key = days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : "Earlier";
    groups[key].push(item);
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-4">
      {loading && items.length === 0 && <p className="px-2 py-2 text-xs text-ink-mute">Loading…</p>}
      {error && <p className="mx-2 rounded-lg bg-pen-tint px-2 py-1.5 text-xs text-pen">{error}</p>}

      {!loading && !error && items.length === 0 && (
        <p className="px-2 py-2 text-xs leading-relaxed text-ink-mute">
          Your questions are saved here, so you can open them again before a test.
        </p>
      )}

      {Object.entries(groups).map(([label, rows]) =>
        rows.length === 0 ? null : (
          <section key={label} className="mb-3">
            <p className="px-2 pb-1 pt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-mute">
              {label}
            </p>
            <ul className="space-y-0.5">
              {rows.map((c) => (
                <li key={c.id}>
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => open(c.id)}
                    onKeyDown={(e) => (e.key === "Enter" ? open(c.id) : null)}
                    className={`group flex cursor-pointer items-start gap-2 rounded-lg px-2 py-2 transition ${
                      c.id === activeId ? "bg-board-tint" : "hover:bg-board-tint/60"
                    }`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-2 block text-[13px] leading-snug text-ink" dir="auto">
                        {c.title || "Untitled session"}
                      </span>
                      <span className="mt-0.5 block font-mono text-[10px] capitalize text-ink-mute">
                        {c.subject || "—"} · class {c.grade ?? "?"}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={(e) => remove(c.id, e)}
                      aria-label={`Delete ${c.title || "session"}`}
                      className="mt-0.5 shrink-0 rounded p-1 text-ink-mute opacity-0 transition hover:text-pen focus-visible:opacity-100 group-hover:opacity-100"
                    >
                      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <path
                          d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"
                          stroke="currentColor"
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ),
      )}
    </div>
  );
}
