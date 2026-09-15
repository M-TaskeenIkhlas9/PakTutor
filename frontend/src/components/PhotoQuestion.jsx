import { useRef, useState } from "react";
import { readPhoto } from "../services/api.js";

/**
 * What it does: Lets a student photograph a question instead of describing it.
 * Parameters: subject (string) - the book she is in; disabled (boolean); onPick (function) -
 *   called with the question text she chooses to ask.
 * Returns: JSX camera button, plus a sheet listing the questions found on the page.
 *
 * The hardest part of asking for help is saying what you are stuck on. This skips it: she
 * points her phone at the page, and picks the question she wants off the list.
 */
export function PhotoQuestion({ subject, disabled, onPick }) {
  const inputRef = useRef(null);
  const [reading, setReading] = useState(false);
  const [found, setFound] = useState(null);
  const [error, setError] = useState("");

  const onFile = async (event) => {
    const file = event.target.files?.[0];
    // Clear it straight away, so choosing the same photo twice still fires a change.
    event.target.value = "";
    if (!file) {
      return;
    }
    setError("");
    setReading(true);
    try {
      const result = await readPhoto(file, subject);
      const questions = result.questions?.length ? result.questions : [result.transcript];
      setFound({ questions, marked: result.marked });
    } catch (err) {
      setError(err.message || "That photo could not be read.");
    } finally {
      setReading(false);
    }
  };

  const ask = (text) => {
    setFound(null);
    onPick(`Solve this question step by step:\n\n${text}`);
  };

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        capture="environment"
        onChange={onFile}
        className="hidden"
        aria-hidden="true"
        tabIndex={-1}
      />
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        disabled={disabled || reading}
        className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-line text-ink-mute transition hover:border-board-line hover:text-board disabled:cursor-not-allowed disabled:opacity-50"
        title="Photograph a question from your book"
        aria-label="Photograph a question from your book"
      >
        {reading ? (
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-board border-t-transparent" />
        ) : (
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 8a2 2 0 0 1 2-2h2l1.2-1.8A1 1 0 0 1 9 4h6a1 1 0 0 1 .8.2L17 6h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
            <circle cx="12" cy="12.5" r="3.2" />
          </svg>
        )}
      </button>

      {error && (
        <p role="alert" className="absolute bottom-full left-0 mb-2 rounded-lg bg-marker/10 px-3 py-2 text-[12px] text-marker">
          {error}
        </p>
      )}

      {found && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 p-0 backdrop-blur-sm sm:items-center sm:p-6">
          <div className="max-h-[80vh] w-full max-w-[640px] overflow-y-auto rounded-t-2xl border border-line bg-paper-card p-5 shadow-page sm:rounded-2xl">
            <div className="mb-3 flex items-baseline justify-between gap-3">
              <h2 className="font-display text-[1.05rem] text-ink">
                {found.questions.length > 1 ? "Which one are you stuck on?" : "Found this question"}
              </h2>
              <button
                type="button"
                onClick={() => setFound(null)}
                className="text-[12px] text-ink-mute underline underline-offset-2 hover:text-ink"
              >
                Close
              </button>
            </div>

            <ul className="space-y-2">
              {found.questions.map((text, index) => (
                <li key={index}>
                  <button
                    type="button"
                    onClick={() => ask(text)}
                    className="w-full rounded-xl border border-line px-3.5 py-3 text-left font-read text-[0.95rem] leading-relaxed text-ink transition hover:border-board-line hover:bg-board-tint/40"
                  >
                    <span className="line-clamp-4 whitespace-pre-wrap">{text}</span>
                    <span className="mt-1.5 block font-sans text-[11px] text-board">
                      Solve this one →
                    </span>
                  </button>
                </li>
              ))}
            </ul>

            <p className="mt-3 text-[11px] text-ink-mute">
              Read from your photo. If a line looks wrong, type the question instead.
            </p>
          </div>
        </div>
      )}
    </>
  );
}
