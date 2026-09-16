import { useState } from "react";
import { deleteNote, updateNote } from "../services/api.js";

/**
 * What it does: One entry in the notebook, editable in place.
 * Parameters: note (object) - the note as stored; sessionId (string); onChanged (function)
 *   - called after a save or a delete so the page reloads.
 * Returns: JSX card.
 *
 * A mistake shows her own line first and the working underneath, folded away. That order is
 * deliberate: the sentence she wrote is the thing worth re-reading, and the full working is
 * there for when it is not enough.
 */
export function NoteCard({ note, sessionId, onChanged }) {
  const [editing, setEditing] = useState(false);
  const [showWorking, setShowWorking] = useState(false);
  const [draft, setDraft] = useState({ title: note.title || "", body: note.body || "" });
  const [busy, setBusy] = useState(false);
  const isMistake = note.kind === "mistake";

  const save = async () => {
    setBusy(true);
    try {
      await updateNote(note.id, {
        session_id: sessionId,
        title: draft.title,
        body: draft.body,
      });
      setEditing(false);
      onChanged?.();
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await deleteNote(note.id, sessionId);
      onChanged?.();
    } finally {
      setBusy(false);
    }
  };

  const togglePin = async () => {
    await updateNote(note.id, { session_id: sessionId, pinned: !note.pinned });
    onChanged?.();
  };

  return (
    <article className="rounded-2xl border border-line bg-paper-card px-4.5 py-4 sm:px-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <span
            className={`inline-block rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] ${
              isMistake ? "bg-marker/12 text-marker" : "bg-board-tint text-board"
            }`}
          >
            {isMistake ? "Mistake" : "Note"}
          </span>
          {note.unit ? (
            <span className="ml-2 font-mono text-[11px] text-ink-mute">Unit {note.unit}</span>
          ) : null}
          {note.reviews > 0 && (
            <span className="ml-2 font-mono text-[11px] text-ink-mute">
              recalled {note.reviews}×
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={togglePin}
            title={note.pinned ? "Unpin" : "Pin to the top"}
            aria-label={note.pinned ? "Unpin this note" : "Pin this note to the top"}
            className={`text-[13px] transition ${note.pinned ? "text-board" : "text-ink-mute hover:text-ink"}`}
          >
            {note.pinned ? "★" : "☆"}
          </button>
          <button
            type="button"
            onClick={() => setEditing((open) => !open)}
            className="font-sans text-[12px] text-ink-mute underline underline-offset-2 hover:text-ink"
          >
            {editing ? "Close" : "Edit"}
          </button>
          <button
            type="button"
            onClick={remove}
            disabled={busy}
            className="font-sans text-[12px] text-ink-mute underline underline-offset-2 hover:text-marker"
          >
            Delete
          </button>
        </div>
      </div>

      {editing ? (
        <div className="mt-3">
          {!isMistake && (
            <input
              value={draft.title}
              onChange={(event) => setDraft({ ...draft, title: event.target.value })}
              placeholder="Title"
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 font-sans text-[15px] font-semibold text-ink outline-none focus:border-board-line"
            />
          )}
          <textarea
            rows={isMistake ? 3 : 6}
            dir="auto"
            value={draft.body}
            onChange={(event) => setDraft({ ...draft, body: event.target.value })}
            placeholder={
              isMistake ? "What will you remember next time?" : "Your note"
            }
            className="mt-2 w-full rounded-lg border border-line bg-paper px-3 py-2 font-sans text-[15px] leading-[1.6] text-ink outline-none focus:border-board-line"
          />
          <button type="button" onClick={save} disabled={busy} className="btn-primary mt-2">
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      ) : (
        <>
          {note.title && (
            <h3 className="mt-2 font-display text-[1.05rem] leading-snug text-ink" dir="auto">
              {note.title}
            </h3>
          )}
          {note.body ? (
            <p
              className={`font-sans leading-[1.6] text-ink ${note.title ? "mt-1" : "mt-2"} ${
                isMistake ? "text-[15px] font-medium" : "text-[15px]"
              }`}
              dir="auto"
            >
              {note.body}
            </p>
          ) : isMistake ? (
            <button
              type="button"
              onClick={() => setEditing(true)}
              className="mt-2 font-sans text-[14px] text-marker underline underline-offset-2"
            >
              You have not written your line for this one yet — add it
            </button>
          ) : null}
        </>
      )}

      {(note.question || note.wrong_turn || note.fix) && (
        <div className="mt-3">
          <button
            type="button"
            onClick={() => setShowWorking((open) => !open)}
            className="font-sans text-[12px] text-ink-mute underline underline-offset-2 hover:text-ink"
          >
            {showWorking
              ? isMistake
                ? "Hide the question and working"
                : "Hide what you saved"
              : isMistake
                ? "Show the question and working"
                : "Show what you saved"}
          </button>
          {showWorking && (
            <dl className="mt-2 space-y-2.5 border-l-2 border-line pl-3.5">
              {note.question && (
                <div>
                  <dt className="eyebrow">The question</dt>
                  <dd className="mt-0.5 font-read text-[14px] leading-[1.6] text-ink" dir="auto">
                    {note.question}
                  </dd>
                </div>
              )}
              {note.wrong_turn && (
                <div>
                  <dt className="eyebrow">Where it went wrong</dt>
                  <dd className="mt-0.5 font-sans text-[14px] leading-[1.55] text-ink" dir="auto">
                    {note.wrong_turn}
                  </dd>
                </div>
              )}
              {note.fix && (
                <div>
                  <dt className="eyebrow">
                    {isMistake ? "The working that was right" : "What you saved"}
                  </dt>
                  <dd className="mt-0.5 font-read text-[14px] leading-[1.6] text-ink" dir="auto">
                    {note.fix}
                  </dd>
                </div>
              )}
            </dl>
          )}
        </div>
      )}
    </article>
  );
}
