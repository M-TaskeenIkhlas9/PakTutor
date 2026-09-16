import { useCallback, useEffect, useRef, useState } from "react";
import { buildPaper, getPaperUnits, markPaper } from "../services/api.js";

/**
 * What it does: Holds one paper attempt: building it, the answers written on it, and its marking.
 * Parameters: subject (string), grade (number) - the book being examined;
 *   sessionId (string) - who is sitting it, so the result is kept.
 * Returns: Object with the paper, chapters, the student's answers and the actions that change them.
 */
export function usePaper(subject, grade, sessionId) {
  const [chapters, setChapters] = useState([]);
  const [paper, setPaper] = useState(null);
  const [scope, setScope] = useState({ unit: null });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [chosen, setChosen] = useState({});
  const [picks, setPicks] = useState({});
  const [written, setWritten] = useState({});
  const [marked, setMarked] = useState(null);
  const [marking, setMarking] = useState(false);

  const attemptStarted = useRef(null);

  useEffect(() => {
    let cancelled = false;
    getPaperUnits(subject, grade)
      .then((data) => {
        if (!cancelled) setChapters(Array.isArray(data?.units) ? data.units : []);
      })
      .catch(() => {
        if (!cancelled) setChapters([]);
      });
    return () => {
      cancelled = true;
    };
  }, [subject, grade]);

  // A new book means the paper on screen belongs to a different subject.
  useEffect(() => {
    setPaper(null);
    setMarked(null);
    setChosen({});
    setPicks({});
    setWritten({});
  }, [subject, grade]);

  // The ids on the paper now open, so building another can avoid repeating them.
  const questionIds = useCallback((built) => {
    const ids = [];
    (built?.sections || []).forEach((section) => {
      (section.questions || []).forEach((question) => ids.push(question.id));
      (section.pairs || []).forEach((pair) => {
        ids.push(pair.question.id);
        if (pair.alternative) ids.push(pair.alternative.id);
      });
    });
    return ids;
  }, []);

  const start = useCallback(
    async (unit, seen) => {
      setLoading(true);
      setError(null);
      setMarked(null);
      setChosen({});
      setPicks({});
      setWritten({});
      try {
        const built = await buildPaper(
          subject,
          grade,
          unit ?? null,
          Math.floor(Math.random() * 100000),
          seen || [],
        );
        setPaper(built);
        setScope({ unit: unit ?? null });
        attemptStarted.current = Date.now();
      } catch (err) {
        setError(err.message || "That paper could not be built.");
        setPaper(null);
      } finally {
        setLoading(false);
      }
    },
    [subject, grade],
  );

  // "New paper" means another paper on the same book or chapter, not back to the start.
  const again = useCallback(() => start(scope.unit, questionIds(paper)), [start, scope.unit, paper, questionIds]);

  const choose = useCallback((questionId, letter) => {
    setChosen((current) => ({ ...current, [questionId]: letter }));
  }, []);

  const pickAlternative = useCallback((pairKey, side) => {
    setPicks((current) => ({ ...current, [pairKey]: side }));
  }, []);

  const write = useCallback((questionId, value) => {
    setWritten((current) => ({ ...current, [questionId]: value }));
  }, []);

  const submit = useCallback(async () => {
    if (!paper || Object.keys(chosen).length === 0) {
      return;
    }
    setMarking(true);
    setError(null);
    try {
      // A question left blank scores nothing, but it still counts against the total,
      // the way it would in the examination hall.
      const submitted = {};
      paper.sections
        .filter((section) => section.questions)
        .forEach((section) => {
          section.questions.forEach((question) => {
            submitted[question.id] = chosen[question.id] || "";
          });
        });
      // Sections B and C carry most of the paper - about 48 of its 60 marks - so what she
      // wrote goes up to be marked alongside the options she ticked. Only the part of each
      // pair she actually chose: the other one was never hers to answer.
      const writtenMarks = paper.sections
        .filter((section) => section.pairs)
        .reduce((total, section) => total + section.marks, 0);
      // Each pair is keyed by its first question's id, and the pick names which side of
      // the "or" she took. Only that side is hers to answer.
      const answersWritten = {};
      paper.sections
        .filter((section) => section.pairs)
        .forEach((section) => {
          section.pairs.forEach((pair) => {
            const side = picks[pair.question.id] || "question";
            const question = side === "alternative" ? pair.alternative : pair.question;
            const text = (written[question?.id] || "").trim();
            if (question?.id && text) {
              answersWritten[question.id] = text;
            }
          });
        });
      setMarked(
        await markPaper(subject, grade, submitted, paper.seed, {
          sessionId,
          unit: paper.unit ?? null,
          writtenMarks,
          written: answersWritten,
        }),
      );
    } catch (err) {
      setError(err.message || "Your answers could not be marked.");
    } finally {
      setMarking(false);
    }
  }, [paper, chosen, picks, written, subject, grade, sessionId]);

  const reset = useCallback(() => {
    setPaper(null);
    setMarked(null);
    setChosen({});
    setPicks({});
    setWritten({});
    setError(null);
  }, []);

  return {
    chapters,
    paper,
    scope,
    loading,
    error,
    chosen,
    picks,
    written,
    marked,
    marking,
    start,
    again,
    choose,
    pickAlternative,
    write,
    submit,
    reset,
  };
}
