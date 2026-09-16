import { useState } from "react";
import { markNoteReviewed } from "../services/api.js";

/**
 * What it does: Asks her about the notes it is time to be asked about again.
 * Parameters: due (Array) - the notes due; sessionId (string); onDone (function) - called
 *   when the last one is answered so the page reloads.
 * Returns: JSX review strip, one note at a time.
 *
 * This is the half of a notebook that does anything. Writing a note is not what makes it
 * stick — being asked about it later is, by a wide margin, and a note nobody is ever asked
 * about is gone inside a week.
 *
 * So she sees the question, or her own line, and has to answer before the card turns over.
 * Saying she had forgotten is not a failure; it sends the note back to the front of the
 * queue, which is exactly where a thing she has not learned yet belongs.
 */
export function ReviewCard({ due, sessionId, onDone }) {
  const [at, setAt] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);

  const note = due[at];
  if (!note) {
    return null;
  }

  const answer = async (recalled) => {
    setBusy(true);
    try {
      await markNoteReviewed(note.id, sessionId, recalled);
      if (at + 1 < due.length) {
        setAt(at + 1);
        setRevealed(false);
      } else {
        onDone?.();
      }
    } finally {
      setBusy(false);
    }
  };

  const isMistake = note.kind === "mistake";
  const prompt =
    (isMistake && note.question) || note.title || "Something you kept from your studying";

  return (
    <section className="mb-6 overflow-hidden rounded-2xl border border-board-line bg-board-tint/40">
      <header className="flex items-baseline justify-between gap-3 border-b border-board-line/60 px-5 py-3">
        <p className="eyebrow">Worth another look</p>
        <p className="font-mono text-[11px] text-ink-mute">
          {at + 1} of {due.length}
        </p>
      </header>

      <div className="px-5 py-5">
        <p className="font-read text-[1.02rem] leading-[1.6] text-ink" dir="auto">
          {prompt}
        </p>

        {!revealed ? (
          <>
            <p className="mt-3 font-sans text-[14px] text-ink-mute">
              {isMistake
                ? "Work it out before you look. Getting it wrong here is worth more than getting it right after reading the answer."
                : "See if you can say it before you look."}
            </p>
            <button
              type="button"
              onClick={() => setRevealed(true)}
              className="btn-primary mt-3"
            >
              Show what I wrote
            </button>
          </>
        ) : (
          <>
            {note.body ? (
              <div className="mt-3 rounded-xl border border-line bg-paper px-3.5 py-3">
                <p className="eyebrow">Your own words</p>
                <p className="mt-1 font-sans text-[15px] font-medium leading-[1.6] text-ink" dir="auto">
                  {note.body}
                </p>
              </div>
            ) : (
              <p className="mt-3 font-sans text-[14px] text-ink-mute">
                You never wrote a line for this one. Open it in the notebook and add one.
              </p>
            )}

            {note.fix && (
              <div className="mt-2.5 rounded-xl border border-line bg-paper px-3.5 py-3">
                <p className="eyebrow">The working that was right</p>
                <p className="mt-1 font-read text-[14px] leading-[1.6] text-ink" dir="auto">
                  {note.fix}
                </p>
              </div>
            )}

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => answer(true)}
                disabled={busy}
                className="rounded-lg bg-board px-3.5 py-2 font-sans text-[14px] font-semibold text-white transition hover:bg-board-deep disabled:opacity-60"
              >
                I remembered it
              </button>
              <button
                type="button"
                onClick={() => answer(false)}
                disabled={busy}
                className="rounded-lg border border-line bg-paper px-3.5 py-2 font-sans text-[14px] font-medium text-ink transition hover:border-board-line disabled:opacity-60"
              >
                I had forgotten — ask me again soon
              </button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
