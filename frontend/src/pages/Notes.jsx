import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell } from "../components/AppShell.jsx";
import { NoteCard } from "../components/NoteCard.jsx";
import { ReviewCard } from "../components/ReviewCard.jsx";
import { useSession } from "../hooks/sessionContext.jsx";
import { useUnits } from "../hooks/useUnits.js";
import { getNotes, getNotesDue, saveNote } from "../services/api.js";

const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

/**
 * What it does: Her notebook — the mistakes she is working through and the notes she keeps.
 * Parameters: None.
 * Returns: JSX page.
 *
 * Two things sit here and they belong together. A mistake carries the question, what went
 * wrong and the correct working, all of which the app filled in when it marked her paper,
 * plus the one line she wrote herself. A note is whatever she wanted to write down.
 *
 * The review strip at the top is the half that does the work: a note nobody is ever asked
 * about is forgotten inside a week, so the book asks.
 */
export default function Notes() {
  const { sessionId, subject, setSubject, grade, setGrade } = useSession();
  const { units } = useUnits(subject, grade);

  const [notes, setNotes] = useState([]);
  const [summary, setSummary] = useState(null);
  const [due, setDue] = useState([]);
  const [kind, setKind] = useState("");
  const [unit, setUnit] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [writing, setWriting] = useState(false);
  const [draft, setDraft] = useState({ title: "", body: "" });

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [book, review] = await Promise.all([
        getNotes(sessionId, { subject, grade, kind: kind || undefined, unit: unit || undefined, search }),
        getNotesDue(sessionId, { subject, grade }),
      ]);
      setNotes(book.notes || []);
      setSummary(book.summary || null);
      setDue(review.due || []);
    } catch (err) {
      setError(err.message || "Your notebook could not be opened.");
    } finally {
      setLoading(false);
    }
  }, [sessionId, subject, grade, kind, unit, search]);

  useEffect(() => {
    load();
  }, [load]);

  const addOwnNote = async () => {
    if (!draft.body.trim()) {
      return;
    }
    try {
      await saveNote({
        session_id: sessionId,
        kind: "note",
        subject,
        grade,
        unit: unit ? Number(unit) : null,
        title: draft.title.trim() || null,
        body: draft.body.trim(),
        source: "notebook",
      });
      setDraft({ title: "", body: "" });
      setWriting(false);
      load();
    } catch (err) {
      setError(err.message || "That note could not be saved.");
    }
  };

  const mistakesByUnit = useMemo(() => {
    const titles = new Map((units || []).map((u) => [u.unit, u.title]));
    return (summary?.units || []).map((row) => ({
      ...row,
      title: titles.get(row.unit) || `Unit ${row.unit}`,
    }));
  }, [summary, units]);

  return (
    <AppShell
      sessionId={sessionId}
      subject={subject}
      onSubjectChange={setSubject}
      grade={grade}
      onGradeChange={setGrade}
      title={`Notebook · ${SUBJECT_LABELS[subject] || subject} · Class ${grade}`}
    >
      <div className="mx-auto w-full max-w-[1040px] px-5 py-7 sm:px-8">
        <header className="mb-6">
          <p className="eyebrow">Your notebook</p>
          <h1 className="mt-1 font-display text-[1.75rem] leading-tight text-ink">
            What you got wrong, and what you want to keep
          </h1>
          {summary && (
            <p className="mt-2 font-sans text-[15px] text-ink-soft">
              {summary.mistakes} mistake{summary.mistakes === 1 ? "" : "s"} ·{" "}
              {summary.notes} note{summary.notes === 1 ? "" : "s"}
              {summary.due > 0 ? ` · ${summary.due} to look at again` : ""}
            </p>
          )}
        </header>

        {due.length > 0 && (
          <ReviewCard
            due={due}
            sessionId={sessionId}
            onDone={load}
          />
        )}

        <div className="mb-5 flex flex-wrap items-center gap-2">
          {[
            ["", "Everything"],
            ["mistake", "Mistakes"],
            ["note", "My notes"],
          ].map(([value, label]) => (
            <button
              key={label}
              type="button"
              onClick={() => setKind(value)}
              className={`rounded-full px-3.5 py-1.5 font-sans text-[13px] font-medium transition ${
                kind === value
                  ? "bg-board text-white"
                  : "border border-line bg-paper-card text-ink-mute hover:border-board-line hover:text-board"
              }`}
            >
              {label}
            </button>
          ))}

          <select
            value={unit}
            onChange={(event) => setUnit(event.target.value)}
            className="rounded-full border border-line bg-paper-card px-3 py-1.5 font-sans text-[13px] text-ink outline-none"
            aria-label="Filter by unit"
          >
            <option value="">All units</option>
            {(units || []).map((u) => (
              <option key={u.unit} value={u.unit}>
                Unit {u.unit}
                {u.title ? ` · ${u.title}` : ""}
              </option>
            ))}
          </select>

          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search your notes"
            className="min-w-[10rem] flex-1 rounded-full border border-line bg-paper-card px-3.5 py-1.5 font-sans text-[13px] text-ink outline-none transition focus:border-board-line"
          />

          <button
            type="button"
            onClick={() => setWriting((open) => !open)}
            className="rounded-full bg-board px-3.5 py-1.5 font-sans text-[13px] font-semibold text-white transition hover:bg-board-deep"
          >
            Write a note
          </button>
        </div>

        {writing && (
          <div className="mb-5 rounded-2xl border border-board-line bg-board-tint/30 p-4">
            <input
              value={draft.title}
              onChange={(event) => setDraft({ ...draft, title: event.target.value })}
              placeholder="Title (optional) — e.g. Log rules"
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 font-sans text-[15px] font-semibold text-ink outline-none focus:border-board-line"
            />
            <textarea
              rows={5}
              dir="auto"
              autoFocus
              value={draft.body}
              onChange={(event) => setDraft({ ...draft, body: event.target.value })}
              placeholder="Write whatever you want to keep. Your own words are what make it stick."
              className="mt-2 w-full rounded-lg border border-line bg-paper px-3 py-2.5 font-sans text-[15px] leading-[1.6] text-ink outline-none focus:border-board-line"
            />
            <div className="mt-2 flex items-center gap-2">
              <button
                type="button"
                onClick={addOwnNote}
                disabled={!draft.body.trim()}
                className="btn-primary"
              >
                Save to my notebook
              </button>
              <button
                type="button"
                onClick={() => setWriting(false)}
                className="font-sans text-[14px] text-ink-mute underline underline-offset-2 hover:text-ink"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {mistakesByUnit.length > 0 && !kind && !unit && (
          <div className="mb-5 rounded-2xl border border-line bg-paper-card px-5 py-4">
            <p className="eyebrow">Where your mistakes are</p>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {mistakesByUnit.map((row) => (
                <button
                  key={row.unit}
                  type="button"
                  onClick={() => setUnit(String(row.unit))}
                  className="rounded-full border border-line bg-paper px-3.5 py-1.5 font-sans text-[13px] text-ink transition hover:border-board-line hover:bg-board-tint"
                >
                  {row.title}
                  <span className="ml-1.5 font-mono text-[11px] text-ink-mute">
                    {row.mistakes}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}

        {error && (
          <p role="alert" className="mb-4 rounded-xl border border-pen/25 bg-pen-tint px-4 py-3 font-sans text-sm text-pen">
            {error}
          </p>
        )}

        {loading ? (
          <p className="font-sans text-[15px] text-ink-mute">Opening your notebook…</p>
        ) : notes.length === 0 ? (
          <EmptyNotebook hasFilters={Boolean(kind || unit || search)} />
        ) : (
          <ul className="grid gap-3">
            {notes.map((note) => (
              <li key={note.id}>
                <NoteCard note={note} sessionId={sessionId} onChanged={load} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </AppShell>
  );
}

/**
 * What it does: Says what a notebook is for, when there is nothing in it yet.
 * Parameters: hasFilters (boolean) - whether a filter is hiding what is there.
 * Returns: JSX.
 */
function EmptyNotebook({ hasFilters }) {
  if (hasFilters) {
    return (
      <p className="font-sans text-[15px] text-ink-mute">
        Nothing matches that. Clear the filters to see the rest of your notebook.
      </p>
    );
  }
  return (
    <div className="rounded-2xl border border-dashed border-line bg-paper-card px-5 py-8 text-center">
      <p className="font-display text-[1.1rem] text-ink">Your notebook is empty.</p>
      <p className="mx-auto mt-2 max-w-[38rem] font-sans text-[15px] leading-[1.6] text-ink-soft">
        Two things go in here. Mistakes, which the app adds for you when it marks a paper —
        the question, what went wrong and the correct working — leaving you one line to
        write. And anything you want to keep, in your own words.
      </p>
      <p className="mx-auto mt-2 max-w-[38rem] font-sans text-[14px] leading-[1.6] text-ink-mute">
        Marks go up when you work out why an answer was wrong, not when you get one right.
      </p>
    </div>
  );
}
