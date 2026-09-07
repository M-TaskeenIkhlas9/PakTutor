import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { QuizModal } from "../components/QuizModal.jsx";
import { AppShell } from "../components/AppShell.jsx";
import { WeakTopics } from "../components/WeakTopics.jsx";
import { useSession } from "../hooks/sessionContext.jsx";
import { useUnits } from "../hooks/useUnits.js";

/**
 * What it does: Practice screen. Pick a unit from your book or type a topic, then answer five
 *   questions written from that book.
 * Parameters: none.
 * Returns: JSX layout for /quiz.
 */
const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

export function Quiz() {
  const navigate = useNavigate();
  const { sessionId, grade, setGrade, subject, setSubject } = useSession();
  const { units, loading: unitsLoading } = useUnits(subject, grade);

  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState("medium");
  const [open, setOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [weakRefresh, setWeakRefresh] = useState(0);

  const start = (chosen) => {
    const value = (chosen ?? topic).trim();
    if (!value) {
      return;
    }
    setTopic(value);
    setOpen(true);
  };

  return (
    <>
      <AppShell
      title={`Practice · ${SUBJECT_LABELS[subject] || subject} Class ${grade}`}
      subtitle="five questions from your book"
      actions={
        <button type="button" onClick={() => navigate("/chat")} className="btn-quiet shrink-0 text-xs">
          Back to study
        </button>
      }
    >
          <div className="mx-auto grid w-full max-w-3xl gap-4 px-4 py-6 sm:px-6">
            <section className="rounded-2xl border border-line bg-paper-card p-4 shadow-page sm:p-5">
              <h1 className="font-sans text-lg font-semibold text-ink">Pick a unit to practise</h1>
              <p className="mt-1 text-sm text-ink-mute">
                Questions are written from your Class {grade} {SUBJECT_LABELS[subject] || subject} textbook.
              </p>

              <div className="mt-4 grid gap-1.5 sm:grid-cols-2">
                {units.map((u) => (
                  <button
                    key={u.unit}
                    type="button"
                    onClick={() => start(u.title || `Unit ${u.unit}`)}
                    className="flex items-baseline gap-2 rounded-xl border border-line bg-paper px-3 py-2.5 text-left transition hover:border-board-line hover:bg-board-tint"
                  >
                    <span className="font-mono text-[11px] text-ink-mute">{String(u.unit).padStart(2, "0")}</span>
                    <span className="min-w-0 flex-1 truncate text-sm text-ink">{u.title || `Unit ${u.unit}`}</span>
                  </button>
                ))}
              </div>

              <form
                className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end"
                onSubmit={(e) => {
                  e.preventDefault();
                  start();
                }}
              >
                <label className="flex-1">
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-mute">
                    Or your own topic
                  </span>
                  <input
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    dir="auto"
                    placeholder="e.g. refraction of light"
                    className="mt-1.5 w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-[15px] outline-none transition focus:border-board-line"
                  />
                </label>
                <button type="submit" className="btn-primary h-[46px]" disabled={!topic.trim()}>
                  Start quiz
                </button>
              </form>

              <div className="mt-4 flex items-center gap-2">
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-mute">Level</span>
                {[
                  { key: "easy", label: "Easy" },
                  { key: "medium", label: "Medium" },
                  { key: "hard", label: "Hard" },
                ].map((l) => (
                  <button
                    key={l.key}
                    type="button"
                    onClick={() => setDifficulty(l.key)}
                    className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                      difficulty === l.key
                        ? "bg-board text-white"
                        : "border border-line bg-paper-card text-ink-mute hover:text-ink"
                    }`}
                  >
                    {l.label}
                  </button>
                ))}
              </div>
            </section>

            <WeakTopics sessionId={sessionId} refreshKey={weakRefresh} onPracticeQuiz={(t) => start(t)} />
          </div>
      </AppShell>

      <QuizModal
        open={open}
        onClose={() => setOpen(false)}
        sessionId={sessionId}
        subject={subject}
        grade={grade}
        topic={topic}
        difficulty={difficulty}
        onEvaluated={() => setWeakRefresh((n) => n + 1)}
      />
    </>
  );
}
