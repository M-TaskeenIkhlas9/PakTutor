import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuiz } from "../hooks/useQuiz.js";

/**
 * What it does: Full-screen modal that generates a quiz, steps through questions, then evaluates answers.
 * Parameters: open (boolean), onClose (function), sessionId (string), subject (string), grade (number), topic (string), difficulty (string), onEvaluated (function).
 * Returns: JSX modal overlay or null when closed.
 */
export function QuizModal({ open, onClose, sessionId, subject, grade, topic, difficulty, onEvaluated }) {
  const navigate = useNavigate();
  const { quiz, loading, evaluating, error, loadQuiz, submitEvaluation, reset, setError } = useQuiz();
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState({});
  const [picked, setPicked] = useState(null);
  const [revealed, setRevealed] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!open) {
      reset();
      setStep(0);
      setAnswers({});
      setPicked(null);
      setRevealed(false);
      setResult(null);
      return;
    }
    reset();
    setStep(0);
    setAnswers({});
    setPicked(null);
    setRevealed(false);
    setResult(null);
    const t = (topic || "").trim();
    if (t && subject && difficulty) {
      loadQuiz(t, subject, difficulty);
    }
  }, [open, topic, subject, difficulty, loadQuiz, reset]);

  if (!open) {
    return null;
  }

  const questions = quiz?.questions || [];
  const current = questions[step];
  const total = questions.length;
  const progress = total ? Math.round(((step + 1) / total) * 100) : 0;

  const pickOption = (letter) => {
    if (!current || revealed) {
      return;
    }
    setPicked(letter);
    setRevealed(true);
    setAnswers((prev) => ({ ...prev, [String(current.id)]: letter }));
  };

  const goNext = async () => {
    try {
      if (!quiz || total !== 5) {
        return;
      }
      if (step < total - 1) {
        setStep((s) => s + 1);
        setPicked(null);
        setRevealed(false);
        return;
      }
      const merged = { ...answers };
      if (current && picked) {
        merged[String(current.id)] = picked;
      }
      const evalResult = await submitEvaluation(quiz.questions, merged, sessionId, topic);
      if (evalResult) {
        setResult(evalResult);
        onEvaluated?.(evalResult);
      }
    } catch (err) {
      setError(err.message || "Quiz flow failed.");
    }
  };

  const close = () => {
    onClose?.();
  };

  const optionRow = (letter, text) => {
    const isCorrect = revealed && letter === current.correct;
    const isWrongPick = revealed && picked === letter && letter !== current.correct;
    const base =
      "flex w-full items-start gap-3 rounded-xl border px-3.5 py-3 text-left text-[15px] transition";
    const state = isCorrect
      ? "border-board bg-board-tint text-ink"
      : isWrongPick
        ? "border-pen bg-pen-tint text-ink"
        : revealed
          ? "border-line bg-paper-card text-ink-mute"
          : "border-line bg-paper-card hover:border-board-line hover:bg-board-tint";
    return (
      <button
        key={letter}
        type="button"
        disabled={revealed}
        onClick={() => pickOption(letter)}
        className={`${base} ${state}`}
        dir="auto"
      >
        <span
          className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-md font-mono text-xs font-semibold ${
            isCorrect
              ? "bg-board text-white"
              : isWrongPick
                ? "bg-pen text-white"
                : "bg-paper text-ink-mute"
          }`}
        >
          {letter}
        </span>
        <span className="min-w-0 flex-1">{text}</span>
        {isCorrect && <span className="font-mono text-xs text-board">correct</span>}
      </button>
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink/45 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Practice quiz"
    >
      <div className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-t-2xl bg-paper-card shadow-lift sm:rounded-2xl">
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0">
            <p className="font-mono text-[11px] uppercase tracking-wider text-board">
              Practice · Class {grade} {subject}
            </p>
            <h2 className="truncate font-sans text-lg font-semibold capitalize text-ink" dir="auto">
              {topic || "Quiz"}
            </h2>
          </div>
          <button
            type="button"
            onClick={close}
            className="rounded-lg px-2 py-1 text-sm text-ink-mute transition hover:bg-paper hover:text-ink"
            aria-label="Close quiz"
          >
            Close
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {loading && (
            <p className="flex items-center gap-2 text-sm text-ink-mute" role="status">
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-board border-t-transparent" />
              Writing five questions from your book…
            </p>
          )}

          {error && (
            <p className="rounded-xl border border-pen/25 bg-pen-tint px-3 py-2 text-sm text-pen" role="alert">
              {error}
            </p>
          )}

          {!loading && !result && current && (
            <div>
              <div className="flex items-center gap-1.5" aria-hidden="true">
                {questions.map((_, i) => (
                  <span
                    key={i}
                    className={`h-1.5 flex-1 rounded-full ${i < step ? "bg-board" : i === step ? "bg-marker" : "bg-line"}`}
                  />
                ))}
              </div>
              <p className="mt-3 font-mono text-[11px] uppercase tracking-wider text-ink-mute">
                Question {step + 1} of {total}
              </p>
              <p className="mt-2 text-[17px] leading-relaxed text-ink" dir="auto">
                {current.question}
              </p>

              <div className="mt-4 grid gap-2">
                {["A", "B", "C", "D"].map((letter) => optionRow(letter, current.options?.[letter]))}
              </div>

              {revealed && (
                <div className="mt-4 rounded-xl border border-line bg-paper p-3 text-sm" dir="auto">
                  <p className="font-sans font-semibold text-ink">
                    {picked === current.correct ? "Right" : `Answer: ${current.correct}`}
                  </p>
                  <p className="mt-1 leading-relaxed text-ink-mute">{current.explanation}</p>
                </div>
              )}

              <div className="mt-5 flex justify-end">
                <button type="button" className="btn-primary" disabled={!revealed || evaluating} onClick={goNext}>
                  {step < total - 1 ? "Next question" : evaluating ? "Marking…" : "See my score"}
                </button>
              </div>
            </div>
          )}

          {result && (
            <div className="py-4 text-center">
              <p className="font-mono text-[11px] uppercase tracking-wider text-ink-mute">Your score</p>
              <p className="mt-1 font-sans text-5xl font-bold text-board">
                {result.correct_count}
                <span className="text-2xl text-ink-mute">/{result.total}</span>
              </p>
              <p className="mt-2 text-sm text-ink-mute">
                {result.score >= 80
                  ? "Strong. Try a harder unit next."
                  : result.score >= 60
                    ? "Solid. Review the ones you missed and go again."
                    : "This topic needs another pass. It is now in your practice list."}
              </p>

              <ul className="mt-5 space-y-2 text-left">
                {(result.feedback || []).map((f) => (
                  <li
                    key={f.id}
                    className={`rounded-xl border px-3 py-2 text-sm ${
                      f.is_correct ? "border-line bg-paper" : "border-pen/25 bg-pen-tint"
                    }`}
                    dir="auto"
                  >
                    <p className="font-medium text-ink">{f.question}</p>
                    <p className="mt-1 font-mono text-[11px] text-ink-mute">
                      you: {f.selected || "—"} · answer: {f.correct}
                    </p>
                    {!f.is_correct && f.explanation && (
                      <p className="mt-1 text-sm leading-relaxed text-ink-mute">{f.explanation}</p>
                    )}
                  </li>
                ))}
              </ul>

              <div className="mt-6 flex flex-wrap justify-center gap-2">
                <button type="button" className="btn-quiet" onClick={close}>
                  Back to studying
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => {
                    close();
                    navigate("/quiz");
                  }}
                >
                  Practise another topic
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
