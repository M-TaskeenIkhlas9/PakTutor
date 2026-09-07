import { useEffect, useState } from "react";
import { getWeakTopics } from "../services/api.js";

/**
 * What it does: Shows the topics a student keeps losing marks on, with a way to practise them.
 * Parameters: sessionId (string), refreshKey (number), onPracticeQuiz (function).
 * Returns: JSX progress panel.
 */
export function WeakTopics({ sessionId, refreshKey = 0, onPracticeQuiz }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      if (!sessionId) {
        return;
      }
      try {
        setLoading(true);
        setError(null);
        const data = await getWeakTopics(sessionId);
        if (!cancelled) {
          setItems(Array.isArray(data?.weak_topics) ? data.weak_topics : []);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Could not load your progress.");
          setItems([]);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [sessionId, refreshKey]);

  const band = (score) =>
    score < 40 ? "border-pen/40 bg-pen-tint" : score < 60 ? "border-marker bg-marker-tint" : "border-line bg-paper";

  return (
    <section className="rounded-2xl border border-line bg-paper-card p-4 shadow-page">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="font-sans text-sm font-semibold text-ink">Needs practice</h2>
        <span className="font-mono text-[11px] text-ink-mute">under 60%</span>
      </div>

      {loading && <p className="mt-3 text-sm text-ink-mute">Checking your quiz history…</p>}

      {error && <p className="mt-3 text-sm text-pen">{error}</p>}

      {!loading && !error && items.length === 0 && (
        <p className="mt-3 text-sm text-ink-mute">
          Nothing here yet. Take a unit quiz and anything you score under 60% on will appear, ready to practise again.
        </p>
      )}

      <ul className="mt-3 space-y-2">
        {items.map((item) => (
          <li
            key={item.topic}
            className={`flex items-center justify-between gap-3 rounded-xl border px-3 py-2 ${band(item.average_score)}`}
          >
            <div className="min-w-0">
              <p className="truncate text-sm font-medium capitalize text-ink">{item.topic}</p>
              <p className="font-mono text-[11px] text-ink-mute">
                {item.average_score}% over {item.attempts || 1} {item.attempts === 1 ? "try" : "tries"}
              </p>
            </div>
            <button type="button" className="btn-quiet shrink-0 px-3 py-1.5 text-xs" onClick={() => onPracticeQuiz(item.topic)}>
              Practise
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
