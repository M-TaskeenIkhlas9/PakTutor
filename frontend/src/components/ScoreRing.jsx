/**
 * What it does: Draws the score as a ring, the way a result slip shows it at a glance.
 *   The ring fills clockwise from the top and takes its colour from how the paper went.
 * Parameters: correct (number), scored (number), size (number).
 * Returns: JSX score ring.
 */
export function ScoreRing({ correct, scored, size = 132 }) {
  const share = scored > 0 ? correct / scored : 0;
  const stroke = 11;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const tone = share >= 0.6 ? "text-board" : share >= 0.4 ? "text-marker" : "text-pen";

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          className="stroke-line"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${circumference * share} ${circumference}`}
          className={`${tone} stroke-current transition-[stroke-dasharray] duration-700 motion-reduce:transition-none`}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <p>
          <span className="block font-sans text-[30px] font-bold leading-none tracking-tight text-ink">
            {correct}
          </span>
          <span className="mt-0.5 block font-sans text-[13px] font-medium text-ink-mute">
            of {scored}
          </span>
        </p>
      </div>
    </div>
  );
}
