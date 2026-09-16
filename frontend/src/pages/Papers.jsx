import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { AppShell } from "../components/AppShell.jsx";
import { PaperSheet } from "../components/PaperSheet.jsx";
import { ScoreRing } from "../components/ScoreRing.jsx";
import { useSession } from "../hooks/sessionContext.jsx";
import { usePaper } from "../hooks/usePaper.js";
import { getPaperSummary } from "../services/api.js";

/**
 * What it does: The papers screen. Sit a full paper or a chapter test made of questions
 *   the Federal Board and the textbook actually printed, then have the objective part
 *   marked and see which chapters cost marks.
 * Parameters: none.
 * Returns: JSX layout for /papers.
 */
const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

export function Papers() {
  const navigate = useNavigate();
  const { sessionId, grade, subject } = useSession();
  const paper = usePaper(subject, grade, sessionId);

  const [bank, setBank] = useState(null);
  const [params, setParams] = useSearchParams();

  // A link can name the paper to sit, so a chapter test can be bookmarked or handed to
  // someone else: /papers?scope=full or /papers?chapter=3
  const { start } = paper;
  useEffect(() => {
    const scope = params.get("scope");
    const chapter = params.get("chapter");
    if (!scope && !chapter) {
      return;
    }
    setParams({}, { replace: true });
    start(chapter ? Number(chapter) : null);
  }, [params, setParams, start]);

  useEffect(() => {
    getPaperSummary()
      .then(setBank)
      .catch(() => setBank(null));
  }, []);

  // Marking should put the result in front of the student, not below the paper.
  useEffect(() => {
    if (paper.marked) {
      document.getElementById("paper-scroll")?.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [paper.marked]);

  const answered = Object.keys(paper.chosen).length;
  const total = paper.paper?.sections?.[0]?.questions?.length || 0;

  return (
    <AppShell
      title={`Papers · ${SUBJECT_LABELS[subject] || subject} Class ${grade}`}
      subtitle="board papers and textbook exercises"
      actions={
        paper.paper ? (
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={paper.reset}
              className="rounded-lg px-2 py-1.5 text-xs font-semibold text-ink-mute transition hover:text-ink"
            >
              Change
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="btn-quiet text-xs"
              title="Print this paper, or save it as a PDF"
            >
              Print
            </button>
            <button type="button" onClick={paper.again} disabled={paper.loading} className="btn-quiet text-xs">
              {paper.loading ? "Building…" : "New paper"}
            </button>
          </div>
        ) : null
      }
    >
      <div id="paper-scroll">
        <div className="mx-auto grid w-full max-w-3xl gap-4 px-4 py-6 sm:px-6">
          {paper.error && (
            <p className="rounded-xl border border-pen bg-pen-tint px-4 py-3 font-sans text-[15px] text-ink">
              {paper.error}
            </p>
          )}

          {!paper.paper && (
            <ScopeChooser
              subject={subject}
              grade={grade}
              chapters={paper.chapters}
              loading={paper.loading}
              bank={bank}
              onStart={paper.start}
            />
          )}

          {paper.marked && (
            <MarkSheet
              marked={paper.marked}
              paper={paper.paper}
              onRevise={(chapter) => navigate(`/chat?ask=${encodeURIComponent(chapter)}`)}
            />
          )}

          {paper.paper && (
            <>
              <PaperSheet
                paper={paper.paper}
                chosen={paper.chosen}
                picks={paper.picks}
                written={paper.written}
                marked={paper.marked}
                onChoose={paper.choose}
                onPick={paper.pickAlternative}
                onWrite={paper.write}
                sessionId={sessionId}
              />

              {!paper.marked && (
                <div className="sticky bottom-0 -mx-4 border-t border-line bg-paper/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6">
                  <div className="flex items-center justify-between gap-3">
                    <p className="font-sans text-[15px] text-ink-mute">
                      {paper.marking
                        ? "Reading your written answers and marking them against your textbook. This takes about a minute."
                        : answered === total
                          ? "Every question answered."
                          : `${total - answered} question${total - answered === 1 ? "" : "s"} still blank.`}
                    </p>
                    <button
                      type="button"
                      onClick={paper.submit}
                      disabled={answered === 0 || paper.marking}
                      className="btn-primary"
                    >
                      {paper.marking ? "Marking…" : "Mark my paper"}
                      {paper.marking && (
                        <span className="ml-2 inline-block h-3 w-3 animate-spin rounded-full border-2 border-white/40 border-t-white align-[-1px]" />
                      )}
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}

/**
 * What it does: Lets the student choose a full paper or a single chapter, and says where
 *   the questions came from before they start.
 * Parameters: subject, grade, chapters, loading, bank, onStart.
 * Returns: JSX chooser panel.
 */
function ScopeChooser({ subject, grade, chapters, loading, bank, onStart }) {
  const book = bank?.books?.find((item) => item.subject === subject && item.grade === grade);

  return (
    <section className="rounded-2xl border border-line bg-paper-card p-5 shadow-page sm:p-6">
      <p className="eyebrow">Sit a paper</p>
      <h1 className="mt-2 font-sans text-xl font-bold tracking-tight text-ink">
        {SUBJECT_LABELS[subject] || subject}, Class {grade}
      </h1>
      <p className="mt-1.5 max-w-measure font-sans text-[15px] leading-[1.6] text-ink-soft">
        Every question below was printed by the Federal Board in a model paper, or by your own
        textbook in its exercises. None of them was written by AI.
      </p>

      {book && (
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2">
          {[
            ["In this book", book.total],
            ["From board papers", book.by_origin?.model_paper || 0],
            ["Tied to an outcome", book.with_outcome || 0],
          ].map(([label, value]) => (
            <div key={label}>
              <dt className="eyebrow">{label}</dt>
              <dd className="font-sans text-lg font-semibold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      )}

      <button
        type="button"
        onClick={() => onStart(null)}
        disabled={loading}
        className="btn-primary mt-5 w-full sm:w-auto"
      >
        {loading ? "Building…" : "Start a full paper"}
      </button>

      {chapters.length > 0 && (
        <div className="mt-6">
          <p className="eyebrow">Or test one chapter</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-[repeat(2,minmax(0,1fr))]">
            {chapters.map((chapter) => (
              <button
                key={chapter.unit}
                type="button"
                onClick={() => onStart(chapter.unit)}
                disabled={loading}
                className="flex min-w-0 items-baseline gap-2.5 rounded-xl border border-line bg-paper px-3.5 py-3 text-left transition hover:border-board-line hover:bg-board-tint disabled:opacity-50"
              >
                <span className="font-mono text-[11px] text-ink-mute">
                  {String(chapter.unit).padStart(2, "0")}
                </span>
                <span className="min-w-0 flex-1 truncate font-sans text-[15px] text-ink">
                  {chapter.title || `Chapter ${chapter.unit}`}
                </span>
                <span className="shrink-0 font-mono text-[11px] text-ink-mute">{chapter.questions}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

/**
 * What it does: Groups a marked paper's questions by the chapter they came from.
 * Parameters: results (Array) - the server's per-question marking.
 * Returns: Array - one row per chapter, weakest first.
 */
function byChapter(results) {
  const chapters = new Map();
  results.forEach((item) => {
    if (!item.marked || !item.unit) return;
    const row = chapters.get(item.unit) || { unit: item.unit, title: item.unit_title, asked: 0, right: 0 };
    row.asked += 1;
    row.right += item.correct ? 1 : 0;
    chapters.set(item.unit, row);
  });
  return [...chapters.values()]
    .map((row) => ({ ...row, share: Math.round((100 * row.right) / row.asked) }))
    .sort((a, b) => a.share - b.share);
}

/**
 * What it does: The marked paper: the score as a ring, then chapter by chapter where the
 *   marks went, then what to go back to.
 * Parameters: marked (object), paper (object), onRevise (function).
 * Returns: JSX result panel.
 */
function MarkSheet({ marked, paper, onRevise }) {
  const written = paper.sections
    .filter((section) => section.pairs)
    .reduce((total, section) => total + section.marks, 0);
  const chapters = byChapter(marked.results || []);
  // Sections B and C carry about 48 of a paper's 60 marks, so a score that leaves them out
  // is not her score. Objective marks count one each; the written ones carry their own.
  const writtenAwarded = marked.written_awarded ?? null;
  const writtenOutOf = marked.written_out_of ?? 0;
  const wholeAwarded = marked.correct + (writtenAwarded ?? 0);
  const wholeOutOf = marked.scored + writtenOutOf;
  const wholePercent = wholeOutOf ? Math.round((1000 * wholeAwarded) / wholeOutOf) / 10 : 0;
  const hasWritten = writtenAwarded !== null && writtenOutOf > 0;

  return (
    <section className="overflow-hidden rounded-2xl border border-line bg-paper-card shadow-page">
      <div className="flex flex-wrap items-center gap-6 border-b border-line px-5 py-6 sm:px-7">
        {wholeOutOf > 0 && <ScoreRing correct={wholeAwarded} scored={wholeOutOf} />}
        <div className="min-w-0 flex-1">
          <p className="eyebrow">Marked</p>
          <p className="mt-1.5 font-sans text-xl font-bold tracking-tight text-ink">
            {wholeOutOf === 0
              ? "Not marked yet"
              : wholePercent >= 60
                ? "Good work."
                : "Worth another look."}
          </p>
          <p className="mt-1 font-sans text-[15px] text-ink-soft">
            {paper.unit ? `Chapter ${paper.unit} test` : "Full paper"}
            {hasWritten ? " · whole paper" : " · objective section"}
            {wholeOutOf > 0 ? ` · ${wholePercent}%` : ""}
          </p>

          <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2">
            {[
              ["Objective", `${marked.correct}/${marked.scored}`],
              [
                "Written",
                hasWritten ? `${writtenAwarded}/${writtenOutOf}` : `—/${written}`,
              ],
              [
                "Not marked",
                String(marked.unmarked.length + (marked.written_unmarked?.length || 0)),
              ],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="eyebrow">{label}</dt>
                <dd className="font-sans text-lg font-semibold text-ink">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      {chapters.length > 0 && (
        <div className="border-b border-line px-5 py-5 sm:px-7">
          <p className="eyebrow">Performance by chapter</p>
          <ul className="mt-3 grid gap-3">
            {chapters.map((row) => (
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
                      row.share >= 60 ? "bg-board" : row.share >= 40 ? "bg-marker" : "bg-pen"
                    }`}
                    style={{ width: `${Math.max(row.share, 3)}%` }}
                  />
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {marked.weak_chapters?.length > 0 && (
        <div className="border-b border-line px-5 py-5 sm:px-7">
          <p className="eyebrow">Next: go back over these</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {marked.weak_chapters.map((chapter) => (
              <button
                key={chapter}
                type="button"
                onClick={() => onRevise(chapter)}
                className="rounded-full border border-line bg-paper px-3.5 py-1.5 font-sans text-[14px] text-ink transition hover:border-board-line hover:bg-board-tint"
              >
                {chapter}
              </button>
            ))}
          </div>
        </div>
      )}

      {(marked.unmarked.length > 0
        || (written > 0 && !hasWritten)
        || marked.written_unmarked?.length > 0) && (
        <div className="px-5 py-4 sm:px-7">
          {marked.unmarked.length > 0 && (
            <p className="font-sans text-[14px] leading-[1.55] text-ink-mute">
              {marked.scored === 0
                ? "None of these questions have a checked answer yet, so this paper could not be marked. The board publishes its model papers without an answer key. Ask the tutor to go through your answers in the meantime."
                : `${marked.unmarked.length} question${marked.unmarked.length === 1 ? "" : "s"} could not be marked automatically and ${marked.unmarked.length === 1 ? "was" : "were"} left out of the score.`}
            </p>
          )}
          {written > 0 && !hasWritten && (
            <p className="mt-2 font-sans text-[14px] leading-[1.55] text-ink-mute">
              You left Sections B and C blank, so the {written} marks there are not in your
              score. They are most of the paper — worth writing out, even roughly.
            </p>
          )}
          {marked.written_unmarked?.length > 0 && (
            <p className="mt-2 font-sans text-[14px] leading-[1.55] text-ink-mute">
              {marked.written_unmarked.length} written answer
              {marked.written_unmarked.length === 1 ? "" : "s"} could not be marked just now.
              Mark the paper again in a moment and they will be picked up.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
