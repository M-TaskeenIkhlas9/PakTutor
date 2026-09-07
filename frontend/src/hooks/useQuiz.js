import { useCallback, useState } from "react";
import { evaluateQuiz, generateQuiz } from "../services/api.js";
import { useSession } from "./sessionContext.jsx";

/**
 * What it does: Loads generated quizzes and submits evaluations against the backend quiz API.
 * Parameters: none.
 * Returns: Quiz payload state, loading/error flags, and generate/evaluate helpers.
 */
export function useQuiz() {
  const { grade } = useSession();
  const [quiz, setQuiz] = useState(null);
  const [loading, setLoading] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setQuizError] = useState(null);

  const reset = useCallback(() => {
    setQuiz(null);
    setQuizError(null);
    setLoading(false);
    setEvaluating(false);
  }, []);

  const loadQuiz = useCallback(async (topic, subject, difficulty) => {
    try {
      setQuizError(null);
      setLoading(true);
      const data = await generateQuiz(topic, subject, difficulty, grade);
      setQuiz(data);
      return data;
    } catch (err) {
      setQuizError(err.message || "Failed to generate quiz.");
      setQuiz(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, [grade]);

  const submitEvaluation = useCallback(async (questions, userAnswers, sessionId, topic) => {
    try {
      setQuizError(null);
      setEvaluating(true);
      return await evaluateQuiz(questions, userAnswers, sessionId, topic);
    } catch (err) {
      setQuizError(err.message || "Failed to evaluate quiz.");
      return null;
    } finally {
      setEvaluating(false);
    }
  }, []);

  return { quiz, loading, evaluating, error, loadQuiz, submitEvaluation, reset, setError: setQuizError };
}
