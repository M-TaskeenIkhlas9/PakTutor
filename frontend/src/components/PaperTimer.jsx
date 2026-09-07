import { useEffect, useMemo, useRef, useState } from "react";

/**
 * What it does: Counts down the time the board allows for a paper, so practice is sat
 *   under the same clock as the examination. It never submits the paper by itself —
 *   running out of time is information, not a punishment.
 * Parameters: minutes (number) - the allowance; running (boolean) - whether the clock ticks.
 * Returns: JSX countdown.
 */
export function PaperTimer({ minutes, running }) {
  const total = Math.max(1, Math.round(minutes)) * 60;
  const [left, setLeft] = useState(total);
  const startedAt = useRef(null);

  useEffect(() => {
    setLeft(total);
    startedAt.current = null;
  }, [total]);

  useEffect(() => {
    if (!running) {
      return undefined;
    }
    // Timing from a start stamp rather than counting ticks keeps the clock honest
    // when the phone sleeps or the tab sits in the background.
    startedAt.current = startedAt.current ?? Date.now();
    const tick = () => {
      const gone = Math.floor((Date.now() - startedAt.current) / 1000);
      setLeft(Math.max(0, total - gone));
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [running, total]);

  const label = useMemo(() => {
    const hours = Math.floor(left / 3600);
    const mins = Math.floor((left % 3600) / 60);
    const secs = left % 60;
    const pad = (value) => String(value).padStart(2, "0");
    return hours > 0 ? `${hours}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
  }, [left]);

  const share = left / total;
  const tone = left === 0 ? "text-pen" : share <= 0.05 ? "text-pen" : share <= 0.2 ? "text-marker" : "text-ink-soft";

  return (
    <span
      role="timer"
      aria-live="off"
      title={`The board allows about ${Math.round(minutes)} minutes for a paper this size.`}
      className={`inline-flex items-baseline gap-1.5 font-mono text-[11px] print:hidden ${tone}`}
    >
      <span className="uppercase tracking-[0.12em] text-ink-mute">
        {left === 0 ? "time up" : running ? "time left" : "time"}
      </span>
      <span className="text-sm font-semibold tabular-nums">{label}</span>
    </span>
  );
}

/**
 * What it does: Works out how long the board would allow for a paper of this size.
 * Parameters: sections (Array) - the paper's sections with their marks.
 * Returns: number - minutes, rounded to a sensible five.
 */
export function allowanceFor(sections) {
  // The board prints 20 minutes for the 12-mark objective section and 2 hours 40 for the
  // 48 marks of written work, so each kind of mark is given the time it is given there.
  const objective = sections.find((section) => section.questions)?.marks || 0;
  const written = sections
    .filter((section) => section.pairs)
    .reduce((total, section) => total + section.marks, 0);
  const minutes = objective * (20 / 12) + written * (160 / 48);
  return Math.max(5, Math.round(minutes / 5) * 5);
}
