import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AppShell } from "../components/AppShell.jsx";
import { ScoreRing } from "../components/ScoreRing.jsx";
import { TrendLine } from "../components/TrendLine.jsx";
import { useSession } from "../hooks/sessionContext.jsx";
import { getPaperAttempts, getPaperProgress } from "../services/api.js";

/**
 * What it does: A student's own record. Every paper she has sat, what she scored, and
 *   which chapters keep costing her marks — the answer to "am I getting better?".
 * Parameters: none.
 * Returns: JSX layout for /progress.
 */
const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

export function Progress() {
  const navigate = useNavigate();
  const { sessionId, subject, grade } = useSession();
  const [progress, setProgress] = useState(null);
  const [attempts, setAttempts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([
      getPaperProgress(sessionId, subject, grade).catch(() => null),
      getPaperAttempts(sessionId, subject, grade).catch(() => ({ attempts: [] })),
    ]).then(([record, list]) => {
      if (cancelled) return;
      setProgress(record);
      setAttempts(list?.attempts || []);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [sessionId, subject, grade]);

  const book = `${SUBJECT_LABELS[subject] || subject} Class ${grade}`;
  const sat = progress?.attempts || 0;

  return (
    <AppShell title={`Progress · ${book}`} subtitle="every paper you have sat">
      <div className="mx-auto grid w-full max-w-3xl gap-4 px-4 py-6 sm:px-6">
        {loading && <p className="font-sans text-[15px] text-ink-mute">Loading your record…</p>}

        {!loading && sat === 0 && (
          <section className="rounded-2xl border border-line bg-paper-card p-6 text-center shadow-page">
            <p className="font-sans text-lg font-semibold text-ink">No papers yet</p>
            <p className="mx-auto mt-1.5 max-w-md font-sans text-[15px] leading-[1.6] text-ink-soft">
              Sit a paper and it will be kept here — your score, the chapters that cost you
              marks, and whether you are improving.
            </p>
            <button type="button" onClick={() => navigate("/papers")} className="btn-primary mt-5">
              Sit your first paper
            </button>
          </section>
        )}

        {!loading && sat > 0 && (
          <>
            <section className="overflow-hidden rounded-2xl border border-line bg-paper-card shadow-page">
              <div className="flex flex-wrap items-center gap-6 border-b border-line px-5 py-6 sm:px-7">
                <ScoreRing correct={progress.correct} scored={progress.scored} />
                <div className="min-w-0 flex-1">
                  <p className="eyebrow">Across every paper</p>
                  <p className="mt-1.5 font-sans text-xl font-bold tracking-tight text-ink">
                    {progress.percentage}% overall
                  </p>
                  <p className="mt-1 font-sans text-[15px] text-ink-soft">
                    {sat} paper{sat === 1 ? "" : "s"} sat in {book}
                  </p>
                </div>
              </div>

              {progress.trend?.length > 1 && (
                <div className="border-b border-line px-5 py-5 sm:px-7">
                  <p className="eyebrow">How it is going</p>
                  <div className="mt-2">
                    <TrendLine trend={progress.trend} />
                  </div>
                </div>
              )}

              {progress.chapters?.length > 0 && (
                <div className="px-5 py-5 sm:px-7">
                  <p className="eyebrow">Chapters, weakest first</p>
                  <ul className="mt-3 grid gap-3">
                    {progress.chapters.map((row) => (
                      <li key={row.unit} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5">
                        <span className="grid h-6 w-6 place-items-center rounded-md bg-paper font-mono text-[11px] text-ink-mute">
                          {row.unit}
                        </span>
                        <span className="truncate font-sans text-[15px] text-ink">
                          {row.title || `Chapter ${row.unit}`}
                        </span>
                        <span className="font-mono text-[11px] text-ink-mute">
                          {row.right}/{row.asked}
                        </span>
                        <span className="col-start-2 col-end-4 h-1.5 overflow-hidden rounded-full bg-paper">
                          <span
                            className={`block h-full rounded-full ${
                              row.percentage >= 60 ? "bg-board" : row.percentage >= 40 ? "bg-marker" : "bg-pen"
                            }`}
                            style={{ width: `${Math.max(row.percentage, 3)}%` }}
                          />
                        </span>
                      </li>
                    ))}
                  </ul>

                  {progress.chapters[0] && progress.chapters[0].percentage < 60 && (
                    <button
                      type="button"
                      onClick={() => navigate(`/papers?chapter=${progress.chapters[0].unit}`)}
                      className="btn-primary mt-5"
                    >
                      Practise {progress.chapters[0].title || `chapter ${progress.chapters[0].unit}`}
                    </button>
                  )}
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-line bg-paper-card p-5 shadow-page sm:p-6">
              <p className="eyebrow">Papers you have sat</p>
              <ul className="mt-3 divide-y divide-line-soft">
                {attempts.map((attempt) => (
                  <li key={attempt.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5">
                    <span className="font-sans text-[15px] text-ink">
                      {attempt.scope === "chapter" ? `Chapter ${attempt.unit} test` : "Full paper"}
                    </span>
                    <span className="font-mono text-[11px] text-ink-mute">
                      {String(attempt.created_at).slice(0, 16)}
                    </span>
                    <span
                      className={`font-sans text-[15px] font-semibold ${
                        attempt.percentage >= 60 ? "text-board" : attempt.percentage >= 40 ? "text-marker" : "text-pen"
                      }`}
                    >
                      {attempt.correct}/{attempt.scored}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}
