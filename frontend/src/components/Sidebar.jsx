import { useState } from "react";
import { SessionList } from "./SessionList.jsx";

/**
 * What it does: The left rail: start a new chat, choose the book, browse its units, and
 *   reopen past sessions.
 * Parameters: sessionId (string), subject (string), onSubjectChange (function), grade (number),
 *   onGradeChange (function), units (array), unitsLoading (boolean), onAskUnit (function),
 *   activeConversationId (number|null), sessionsRefreshKey (number), onOpenConversation (function),
 *   onNewChat (function), onCloseMobile (function).
 * Returns: JSX sidebar content, used both as a fixed column and inside the mobile drawer.
 */
const SUBJECTS = [
  { slug: "physics", label: "Physics" },
  { slug: "chemistry", label: "Chemistry" },
  { slug: "biology", label: "Biology" },
  { slug: "mathematics", label: "Maths" },
];

export function Sidebar({
  sessionId,
  subject,
  onSubjectChange,
  grade,
  onGradeChange,
  units = [],
  unitsLoading,
  onAskUnit,
  activeConversationId,
  sessionsRefreshKey,
  onOpenConversation,
  onNewChat,
  onCloseMobile,
}) {
  const [contentsOpen, setContentsOpen] = useState(true);
  const [openUnit, setOpenUnit] = useState(null);

  const ask = (question) => {
    onAskUnit?.(question);
    onCloseMobile?.();
  };

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper-card">
      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={() => {
            onNewChat?.();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-board-line bg-paper-card px-3 py-2.5 text-sm font-semibold text-ink transition hover:bg-board-tint"
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
          </svg>
          New chat
        </button>
      </div>

      <div className="px-3 pb-3">
        <div className="rounded-xl border border-line bg-paper-card p-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="eyebrow">Your book</p>
            <div className="inline-flex rounded-full border border-line p-0.5" role="radiogroup" aria-label="Class">
              {[9, 10].map((g) => (
                <button
                  key={g}
                  type="button"
                  role="radio"
                  aria-checked={Number(grade) === g}
                  onClick={() => onGradeChange(g)}
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold transition ${
                    Number(grade) === g ? "bg-board text-white" : "text-ink-mute hover:text-ink"
                  }`}
                >
                  {g}
                </button>
              ))}
            </div>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-1.5">
            {SUBJECTS.map((s) => (
              <button
                key={s.slug}
                type="button"
                onClick={() => onSubjectChange(s.slug)}
                aria-pressed={subject === s.slug}
                className={`rounded-lg px-2 py-1.5 text-xs font-semibold transition ${
                  subject === s.slug
                    ? "bg-board text-white"
                    : "bg-paper text-ink-mute hover:bg-board-tint hover:text-ink"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="px-3 pb-2">
        <button
          type="button"
          onClick={() => setContentsOpen((v) => !v)}
          aria-expanded={contentsOpen}
          className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left transition hover:bg-paper-card"
        >
          <span className="eyebrow">
            Contents · {units.length} units
          </span>
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
            className={`text-ink-mute transition ${contentsOpen ? "rotate-180" : ""}`}
          >
            <path d="m6 9 6 6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>

        {contentsOpen && (
          <div className="mt-1 max-h-64 overflow-y-auto rounded-lg border border-line bg-paper-card p-1">
            {unitsLoading && <p className="px-2 py-2 text-xs text-ink-mute">Loading contents…</p>}
            {!unitsLoading && units.length === 0 && (
              <p className="px-2 py-2 text-xs text-ink-mute">No units indexed for this book.</p>
            )}
            {units.map((u) => {
              const active = openUnit === u.unit;
              return (
                <div key={u.unit}>
                  <button
                    type="button"
                    onClick={() => setOpenUnit(active ? null : u.unit)}
                    className={`flex w-full items-baseline gap-2 rounded-md px-2 py-1.5 text-left text-[13px] transition ${
                      active ? "bg-board-tint text-ink" : "text-ink hover:bg-board-tint/60"
                    }`}
                  >
                    <span className="font-mono text-[10px] text-ink-mute">{String(u.unit).padStart(2, "0")}</span>
                    <span className="min-w-0 flex-1 truncate">{u.title || `Unit ${u.unit}`}</span>
                  </button>
                  {active && (
                    <div className="mb-1 flex flex-wrap gap-1 px-2 pb-1.5 pt-1">
                      {[
                        ["Explain", `Explain unit ${u.unit} in simple words`],
                        ["MCQs", `Unit ${u.unit} MCQs with answers`],
                        ["Short Qs", `Unit ${u.unit} short questions`],
                        ["Numericals", `Unit ${u.unit} numericals solved`],
                      ].map(([label, question]) => (
                        <button
                          key={label}
                          type="button"
                          onClick={() => ask(question)}
                          className="rounded-md border border-line bg-paper px-2 py-1 text-[11px] font-medium text-ink transition hover:border-board-line hover:bg-board-tint"
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <p className="eyebrow px-5 pb-1">Sessions</p>
      <SessionList
        sessionId={sessionId}
        activeId={activeConversationId}
        refreshKey={sessionsRefreshKey}
        onOpen={(conversation) => {
          onOpenConversation?.(conversation);
          onCloseMobile?.();
        }}
        onAfterDelete={onNewChat}
      />

    </div>
  );
}
