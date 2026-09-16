import { useState } from "react";
import { saveNote } from "../services/api.js";

/**
 * What it does: Saves something into her notebook, asking her for the one part that has to
 *   be hers.
 * Parameters: sessionId (string); subject (string); grade (number); unit (number|null);
 *   kind ("mistake"|"note"); question/wrongTurn/fix (strings) - what the app already knows;
 *   source (string) - where it came from; label (string) - the button's wording;
 *   compact (boolean) - a quieter button for sitting under an answer.
 * Returns: JSX button, and the one line it asks her to write.
 *
 * The app knows the question, what went wrong and the correct working, because it has just
 * marked them. What it will not write is the sentence she tells her future self — material
 * a student produces is remembered better than material she is handed, even when the handed
 * material is read several times, and that sentence is the whole point of the entry.
 */
export function AddToNotebook({
  sessionId,
  subject,
  grade,
  unit = null,
  kind = "mistake",
  question = "",
  wrongTurn = "",
  fix = "",
  source = "",
  label = "Add to my notebook",
  compact = false,
}) {
  const [open, setOpen] = useState(false);
  const [takeaway, setTakeaway] = useState("");
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const words = takeaway.trim();
      await saveNote({
        session_id: sessionId,
        kind,
        subject,
        grade,
        unit,
        // A note with no title gives the review card nothing to ask about, so the first
        // line of what she wrote becomes its name.
        title: kind === "note" && words ? words.split(/[.\n]/)[0].slice(0, 70) : null,
        body: words,
        question: question || null,
        wrong_turn: wrongTurn || null,
        fix: fix || null,
        source: source || null,
      });
      setSaved(true);
      setOpen(false);
    } catch (err) {
      setError(err.message || "That note could not be saved.");
    } finally {
      setSaving(false);
    }
  };

  if (saved) {
    return (
      <p className={`font-sans text-[12px] text-board ${compact ? "mt-2" : "mt-3"}`}>
        Saved to your notebook.
      </p>
    );
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={
          compact
            ? "mt-2 rounded-full border border-line bg-paper-card px-3 py-1.5 text-[12px] font-medium text-ink-mute transition hover:border-board-line hover:bg-board-tint hover:text-board"
            : "mt-3 inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-3 py-1.5 font-sans text-[13px] font-medium text-ink transition hover:border-board-line hover:bg-board-tint"
        }
      >
        {label}
      </button>
    );
  }

  return (
    <div className="mt-3 rounded-xl border border-board-line bg-board-tint/40 px-3.5 py-3">
      <label
        className="eyebrow"
        htmlFor={`takeaway-${question.slice(0, 12)}-${unit ?? "x"}`}
      >
        {kind === "mistake" ? "What will you remember next time?" : "Your note"}
      </label>
      <p className="mt-0.5 font-sans text-[12px] leading-[1.45] text-ink-mute">
        {kind === "mistake"
          ? "One line, in your own words. This is the part that makes it stick — I am keeping the question and the working for you."
          : "In your own words, so it stays with you."}
      </p>
      <textarea
        id={`takeaway-${question.slice(0, 12)}-${unit ?? "x"}`}
        rows={2}
        dir="auto"
        autoFocus
        value={takeaway}
        onChange={(event) => setTakeaway(event.target.value)}
        placeholder={
          kind === "mistake"
            ? "e.g. check the sign before squaring both sides"
            : "Write it however you like."
        }
        className="mt-2 w-full rounded-lg border border-line bg-paper px-3 py-2 font-sans text-[14px] leading-[1.55] text-ink outline-none transition focus:border-board-line"
      />
      {error && <p className="mt-1.5 font-sans text-[12px] text-marker">{error}</p>}
      <div className="mt-2 flex items-center gap-2">
        <button
          type="button"
          onClick={save}
          disabled={saving || (!takeaway.trim() && !question)}
          className="rounded-lg bg-board px-3 py-1.5 font-sans text-[13px] font-semibold text-white transition hover:bg-board-deep disabled:cursor-not-allowed disabled:bg-line disabled:text-ink-mute"
        >
          {saving ? "Saving…" : "Save"}
        </button>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="font-sans text-[13px] text-ink-mute underline underline-offset-2 hover:text-ink"
        >
          Cancel
        </button>
        {kind === "mistake" && (
          <span className="ml-auto font-sans text-[11px] text-ink-mute">
            You can write this later
          </span>
        )}
      </div>
    </div>
  );
}
