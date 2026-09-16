import { useState } from "react";

import { PaperTimer, allowanceFor } from "./PaperTimer.jsx";
import { scriptProps } from "../lib/text.js";
import { AddToNotebook } from "./AddToNotebook.jsx";

/**
 * What it does: Renders an assembled paper the way the board prints one: a masthead, a
 *   banded section heading, marks in the right margin, and the two alternatives of a
 *   choice separated by OR.
 * Parameters: paper (object), chosen/picks/written (objects) - the student's answers,
 *   sessionId (string) - so a wrong answer can be kept in her notebook,
 *   marked (object|null) - server marking, and the handlers that record an answer.
 * Returns: JSX examination paper.
 */
const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

const ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"];

/**
 * What it does: Applies the right script and direction to a line without losing its styling.
 * Parameters: text (string) - the line to show; base (string) - the classes it already has.
 * Returns: Object - props to spread onto the element.
 */
function lineProps(text, base) {
  const { className, ...rest } = scriptProps(text);
  return { className: className ? `${base} ${className}` : base, ...rest };
}

/**
 * What it does: Names the paper the way the board labels it.
 * Parameters: grade (number) - 9 or 10.
 * Returns: string - "SSC-I" for class 9, "SSC-II" for class 10.
 */
function examLabel(grade) {
  return grade === 10 ? "SSC-II" : "SSC-I";
}

/**
 * What it does: Finds the marking for one question.
 * Parameters: marked (object|null) - the server's reply; id (string) - the question id.
 * Returns: object|null - that question's result.
 */
function resultFor(marked, id) {
  return marked?.results?.find((item) => item.id === id) || null;
}

/**
 * What it does: Finds the marking for one written answer.
 * Parameters: marked (object|null) - the server's reply; id (string) - the question id.
 * Returns: object|null.
 */
function writtenResultFor(marked, id) {
  return marked?.written_results?.find((item) => item.id === id) || null;
}

export function PaperSheet({
  paper,
  chosen,
  picks,
  written,
  marked,
  onChoose,
  onPick,
  onWrite,
  sessionId,
}) {
  if (!paper) {
    return null;
  }
  const subject = SUBJECT_LABELS[paper.subject] || paper.subject;
  const allowance = allowanceFor(paper.sections);

  return (
    <article className="rounded-2xl border border-line bg-paper-card shadow-page">
      <header className="border-b border-line px-5 py-7 text-center sm:px-8">
        <p className="eyebrow">Federal Board {examLabel(paper.grade)} Examination</p>
        <h1 className="mt-2.5 font-sans text-[28px] font-bold leading-none tracking-[-0.02em] text-ink sm:text-[34px]">
          {subject}
          <span className="ml-2.5 font-normal text-ink-mute">Class {paper.grade}</span>
        </h1>
        {/* The double rule a printed paper carries under its masthead. */}
        <span className="mx-auto mt-4 block h-px w-full max-w-sm bg-line" />
        <span className="mx-auto mt-[3px] block h-px w-full max-w-sm bg-line" />
        <p className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 font-sans text-[15px] text-ink-soft">
          <span>{paper.unit ? `Chapter ${paper.unit} test` : "Full paper"}</span>
          <span>{paper.total_marks} marks</span>
          <PaperTimer minutes={allowance} running={!marked} />
        </p>
        <p className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-board-line bg-board-tint px-3 py-1 font-mono text-[10px] uppercase tracking-[0.12em] text-board">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 6 9 17l-5-5" />
          </svg>
          Real questions · none written by AI
        </p>
      </header>

      {paper.sections.map((section) => (
        <section key={section.section} className="border-b border-line last:border-b-0">
          <div className="flex items-baseline justify-between gap-3 bg-paper-deep px-5 py-2.5 sm:px-8">
            <h2 className="font-sans text-sm font-bold uppercase tracking-[0.1em] text-ink">
              Section – {section.section}
              <span className="ml-2 font-normal normal-case tracking-normal text-ink-mute">{section.title}</span>
            </h2>
            <span className="shrink-0 font-mono text-[11px] text-ink-mute">Marks {section.marks}</span>
          </div>
          <p className="px-5 pt-3 font-sans text-[15px] text-ink-soft sm:px-8">{section.instruction}</p>
          {section.questions && <MarkingNote questions={section.questions} />}

          {section.questions && (
            <ObjectiveSection
              questions={section.questions}
              chosen={chosen}
              marked={marked}
              onChoose={onChoose}
              notebook={{ sessionId, subject: paper.subject, grade: paper.grade }}
            />
          )}

          {section.pairs && (
            <ol className="px-5 py-3 sm:px-8">
              {section.pairs.map((pair, index) => (
                <ChoiceQuestion
                  key={pair.question.id}
                  label={section.section === "B" ? `(${ROMAN[index] || index + 1})` : `Q.${index + 3}`}
                  pair={pair}
                  picked={picks[pair.question.id] || "question"}
                  written={written}
                  onPick={(side) => onPick(pair.question.id, side)}
                  onWrite={onWrite}
                  marked={marked}
                  notebook={{ sessionId, subject: paper.subject, grade: paper.grade }}
                />
              ))}
            </ol>
          )}
        </section>
      ))}

      {paper.notes?.length > 0 && (
        <footer className="border-t border-line px-5 py-4 sm:px-8">
          {paper.notes.map((note) => (
            <p key={note} className="font-read text-sm text-ink-mute">
              {note}
            </p>
          ))}
        </footer>
      )}
    </article>
  );
}

/**
 * What it does: The objective section, shown one question at a time while the paper is
 *   being sat and as a full list once it has been marked.
 *
 *   Research on online assessment is consistent on this: a single question per screen
 *   lowers the load the interface itself imposes and keeps a test-taker's attention on
 *   the question rather than on the twelve below it. The grid above is the board's own
 *   answer sheet in miniature, and doubles as the progress the student can see.
 *
 * Parameters: questions (Array); chosen (object); marked (object|null); onChoose (function).
 * Returns: JSX section body.
 */
function ObjectiveSection({ questions, chosen, marked, onChoose, notebook }) {
  const [at, setAt] = useState(0);

  // Once a paper is marked the student is reviewing, not answering, so the whole
  // section is laid out together with its ticks and crosses.
  if (marked) {
    return (
      <ol className="px-5 py-3 sm:px-8">
        {questions.map((question, index) => (
          <ObjectiveQuestion
            key={question.id}
            number={index + 1}
            question={question}
            chosen={chosen[question.id]}
            result={resultFor(marked, question.id)}
            onChoose={onChoose}
            notebook={notebook}
          />
        ))}
      </ol>
    );
  }

  const current = questions[Math.min(at, questions.length - 1)];
  const answered = questions.filter((question) => chosen[question.id]).length;

  return (
    <div className="px-5 py-4 sm:px-8">
      {/* On paper the whole section has to be there: one question at a time is right for
          a screen, useless for something she writes on at a desk. */}
      <ol className="hidden print:block">
        {questions.map((question, index) => (
          <ObjectiveQuestion
            key={`print-${question.id}`}
            number={index + 1}
            question={question}
            chosen={chosen[question.id]}
            result={null}
            onChoose={() => {}}
          />
        ))}
      </ol>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 print:hidden">
        <ol className="flex flex-wrap gap-1.5" aria-label="Questions">
          {questions.map((question, index) => {
            const done = Boolean(chosen[question.id]);
            const here = index === at;
            return (
              <li key={question.id}>
                <button
                  type="button"
                  onClick={() => setAt(index)}
                  aria-current={here ? "step" : undefined}
                  aria-label={`Question ${index + 1}${done ? ", answered" : ""}`}
                  className={`h-7 w-7 rounded-md border font-mono text-[11px] transition ${
                    here
                      ? "border-board bg-board text-white"
                      : done
                        ? "border-board-line bg-board-tint text-board"
                        : "border-line bg-paper text-ink-mute hover:border-board-line"
                  }`}
                >
                  {index + 1}
                </button>
              </li>
            );
          })}
        </ol>
        <span className="font-mono text-[11px] text-ink-mute">
          {answered} of {questions.length} answered
        </span>
      </div>

      <ol className="mt-2 print:hidden">
        <ObjectiveQuestion
          key={current.id}
          number={at + 1}
          question={current}
          chosen={chosen[current.id]}
          result={null}
          onChoose={onChoose}
        />
      </ol>

      <div className="flex items-center justify-between gap-3 print:hidden">
        <button
          type="button"
          onClick={() => setAt((index) => Math.max(0, index - 1))}
          disabled={at === 0}
          className="btn-quiet text-sm disabled:opacity-40"
        >
          Previous
        </button>
        <button
          type="button"
          onClick={() => setAt((index) => Math.min(questions.length - 1, index + 1))}
          disabled={at >= questions.length - 1}
          className="btn-quiet text-sm disabled:opacity-40"
        >
          Next
        </button>
      </div>
    </div>
  );
}

/**
 * What it does: One multiple choice question with its four options and, after marking,
 *   the result written beside it in red or green.
 * Parameters: number (number), question (object), chosen (string), result (object|null), onChoose (function).
 * Returns: JSX list item.
 */
function ObjectiveQuestion({ number, question, chosen, result, onChoose, notebook }) {
  const locked = Boolean(result);

  return (
    <li className="border-b border-line-soft py-4 last:border-b-0">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 w-5 shrink-0 font-mono text-xs text-ink-mute">{number}.</span>
        <p {...lineProps(question.text, "min-w-0 flex-1 font-sans text-base leading-[1.55] text-ink")}>
          {question.text}
        </p>
        {result?.marked ? (
          <span
            className={`shrink-0 font-sans text-lg leading-none ${result.correct ? "text-board" : "text-pen"}`}
            aria-label={result.correct ? "Correct" : "Wrong"}
          >
            {result.correct ? "\u2713" : "\u2717"}
          </span>
        ) : (
          <span className="shrink-0 font-mono text-[11px] text-ink-mute">{question.marks}</span>
        )}
      </div>

      <div className="mt-2.5 grid gap-1.5 pl-8 sm:grid-cols-2">
        {["A", "B", "C", "D"].map((letter) => {
          const text = question.options?.[letter];
          if (!text) return null;
          const isChosen = chosen === letter;
          const isAnswer = result?.marked && result.answer === letter;
          const isWrong = result?.marked && isChosen && !result.correct;

          let tone = "border-line bg-paper hover:border-board-line hover:bg-board-tint";
          if (isAnswer) tone = "border-board bg-board-tint";
          else if (isWrong) tone = "border-pen bg-pen-tint";
          // A question that could not be marked must not colour the choice green, or an
          // unchecked guess reads as a confirmed right answer.
          else if (isChosen) tone = locked ? "border-line bg-paper-deep" : "border-board-line bg-board-tint";

          return (
            <button
              key={letter}
              type="button"
              disabled={locked}
              onClick={() => onChoose(question.id, letter)}
              aria-pressed={isChosen}
              className={`flex items-baseline gap-2 rounded-xl border px-3 py-2 text-left transition disabled:cursor-default ${tone}`}
            >
              <span className="font-mono text-[11px] font-semibold text-ink-mute">{letter}</span>
              <span {...lineProps(text, "min-w-0 flex-1 font-sans text-base leading-[1.45] text-ink")}>{text}</span>
            </button>
          );
        })}
      </div>

      {result && (
        <p
          className={`mt-3 pl-9 font-sans text-[15px] leading-[1.5] ${
            !result.marked ? "text-ink-mute" : result.correct ? "text-board" : "text-pen"
          }`}
        >
          {!result.marked
            ? result.note
            : result.correct
              ? `Correct. ${result.explanation}`
              : `The answer is ${result.answer}. ${result.explanation}`}
        </p>
      )}

      {/* A wrong answer is the most useful thing on a marked paper, and the moment she is
          looking at it is the only moment she will write anything about it. */}
      {result?.marked && !result.correct && notebook?.sessionId && (
        <div className="pl-9 print:hidden">
          <AddToNotebook
            sessionId={notebook.sessionId}
            subject={notebook.subject}
            grade={notebook.grade}
            unit={question.unit ?? result.unit ?? null}
            kind="mistake"
            question={question.text}
            wrongTurn={`You chose ${result.chosen}. The answer is ${result.answer}.`}
            fix={result.explanation || ""}
            source="paper"
            label="Keep this mistake"
          />
        </div>
      )}
    </li>
  );
}

/**
 * What it does: Says up front how much of a section can be marked automatically, since the
 *   board publishes its model papers without an answer key.
 * Parameters: questions (Array) - the section's objective questions.
 * Returns: JSX note, or nothing when every question can be marked.
 */
function MarkingNote({ questions }) {
  const markable = questions.filter((question) => question.has_key).length;
  if (markable === questions.length) {
    return null;
  }
  return (
    <p className="mx-5 mt-2 font-sans text-[13px] leading-[1.5] text-ink-mute sm:mx-8">
      {markable === 0
        ? "None of these answers have been checked yet, so this section is not marked automatically. Answer it, then ask the tutor to go through it with you."
        : `${markable} of ${questions.length} of these can be marked automatically. The rest are still being checked, and are left out of the score.`}
    </p>
  );
}

/**
 * What it does: One question with an OR alternative, as the board sets Sections B and C.
 *   The student picks which half to attempt and writes underneath it.
 * Parameters: label (string), pair (object), picked (string), written (object), onPick/onWrite (functions).
 * Returns: JSX list item.
 */
function ChoiceQuestion({ label, pair, picked, written, onPick, onWrite, marked, notebook }) {
  const sides = [
    { key: "question", question: pair.question },
    { key: "alternative", question: pair.alternative },
  ].filter((side) => side.question);

  const active = sides.find((side) => side.key === picked) || sides[0];

  return (
    <li className="border-b border-line-soft py-5 last:border-b-0">
      <div className="grid items-stretch gap-3 sm:grid-cols-[1fr_auto_1fr]">
        <ChoiceHalf
          label={label}
          question={sides[0].question}
          selected={active?.key === sides[0].key}
          single={sides.length === 1}
          onSelect={() => onPick(sides[0].key)}
        />
        {sides.length === 2 && (
          <div className="flex items-center justify-center gap-3 sm:flex-col">
            <span className="h-px flex-1 bg-line sm:h-auto sm:w-px" />
            <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-ink-mute">
              or
            </span>
            <span className="h-px flex-1 bg-line sm:h-auto sm:w-px" />
          </div>
        )}
        {sides.length === 2 && (
          <ChoiceHalf
            label={null}
            question={sides[1].question}
            selected={active?.key === sides[1].key}
            single={false}
            onSelect={() => onPick(sides[1].key)}
          />
        )}
      </div>

      {active && (
        <div className="mt-3">
          <label className="eyebrow" htmlFor={`answer-${active.question.id}`}>
            {sides.length === 2 ? "Your answer to the part you chose" : "Your answer"}
          </label>
          <textarea
            id={`answer-${active.question.id}`}
            rows={active.question.marks >= 5 ? 7 : 4}
            dir="auto"
            readOnly={Boolean(marked)}
            value={written[active.question.id] || ""}
            onChange={(event) => onWrite(active.question.id, event.target.value)}
            placeholder="Write your answer here."
            className={`mt-1.5 w-full rounded-xl border border-line px-3.5 py-3 font-sans text-base leading-[1.6] text-ink outline-none transition focus:border-board-line ${
              marked ? "bg-paper-card" : "bg-paper"
            }`}
          />
          <WrittenMark result={writtenResultFor(marked, active.question.id)} />
          {(() => {
            const scored = writtenResultFor(marked, active.question.id);
            if (!scored?.marked || scored.awarded >= scored.out_of || !notebook?.sessionId) {
              return null;
            }
            return (
              <div className="print:hidden">
                <AddToNotebook
                  sessionId={notebook.sessionId}
                  subject={notebook.subject}
                  grade={notebook.grade}
                  unit={active.question.unit ?? null}
                  kind="mistake"
                  question={active.question.text}
                  wrongTurn={(scored.missing || []).join("; ")}
                  fix={scored.model_answer || ""}
                  source="paper"
                  label="Keep this mistake"
                />
              </div>
            );
          })()}
        </div>
      )}
    </li>
  );
}

/**
 * What it does: Shows what a written answer scored and what it cost her.
 * Parameters: result (object|null) - the marking for this one answer.
 * Returns: JSX marking panel, or nothing before the paper is marked.
 *
 * The mark alone tells her she lost two marks; it does not tell her why, which is the only
 * part she can act on. So what she got, what she missed and the full-marks answer are all
 * laid out — the missing points first, because that is what she is here for.
 */
function WrittenMark({ result }) {
  if (!result) {
    return null;
  }
  if (!result.marked) {
    return (
      <p className="mt-2 rounded-lg bg-paper-card px-3 py-2 font-sans text-[13px] text-ink-mute">
        {result.note || "This answer could not be marked just now."}
      </p>
    );
  }

  const full = result.awarded >= result.out_of;
  const half = result.awarded >= result.out_of / 2;
  const tone = full ? "text-board" : half ? "text-ink" : "text-marker";

  return (
    <div className="mt-2.5 rounded-xl border border-line bg-paper-card px-3.5 py-3">
      <p className={`font-display text-[1.02rem] ${tone}`}>
        {result.awarded} out of {result.out_of}
      </p>
      {result.note && (
        <p className="mt-1 font-sans text-[13px] leading-[1.5] text-ink" dir="auto">
          {result.note}
        </p>
      )}
      {result.missing?.length > 0 && (
        <>
          <p className="eyebrow mt-3">What lost the marks</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 font-sans text-[13px] text-ink">
            {result.missing.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </>
      )}
      {result.right?.length > 0 && (
        <>
          <p className="eyebrow mt-3">What earned marks</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 font-sans text-[13px] text-ink-mute">
            {result.right.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </>
      )}
      {result.model_answer && (
        <>
          <p className="eyebrow mt-3">Full marks would look like</p>
          <p className="mt-1 font-read text-[13px] leading-[1.6] text-ink" dir="auto">
            {result.model_answer}
          </p>
        </>
      )}
    </div>
  );
}

/**
 * What it does: One half of an OR choice, selectable and showing its own marks.
 * Parameters: label (string|null), question (object), selected (bool), single (bool), onSelect (function).
 * Returns: JSX selectable panel.
 */
function ChoiceHalf({ label, question, selected, single, onSelect }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`flex h-full flex-col rounded-xl border px-3.5 py-3 text-left transition ${
        selected || single ? "border-board-line bg-board-tint" : "border-line bg-paper hover:border-board-line"
      }`}
    >
      <span className="flex items-baseline justify-between gap-2">
        <span className="font-mono text-[11px] text-ink-mute">{label || " "}</span>
        <span className="font-mono text-[11px] text-ink-mute">
          {question.marks_label || question.marks}
        </span>
      </span>
      <span {...lineProps(question.text, "mt-1 font-sans text-base leading-[1.5] text-ink")}>
        {question.text}
      </span>
      {question.slo_code && (
        <span className="mt-2 font-mono text-[10px] uppercase tracking-[0.1em] text-ink-mute">
          {question.slo_code}
        </span>
      )}
    </button>
  );
}
