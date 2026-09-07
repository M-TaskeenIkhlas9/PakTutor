/**
 * What it does: Draws the score of each paper in the order they were sat, so a student
 *   can see the shape of their own progress rather than a list of numbers.
 * Parameters: trend (Array) - each attempt's percentage, oldest first.
 * Returns: JSX chart, or nothing when there is not yet a line to draw.
 */
export function TrendLine({ trend = [] }) {
  if (trend.length < 2) {
    return null;
  }
  const width = 100;
  const height = 34;
  const step = width / (trend.length - 1);
  const points = trend.map((point, index) => {
    const y = height - (Math.max(0, Math.min(100, point.percentage)) / 100) * height;
    return `${(index * step).toFixed(1)},${y.toFixed(1)}`;
  });

  const first = trend[0].percentage;
  const last = trend[trend.length - 1].percentage;
  const rising = last >= first;

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none"
           className={`h-12 w-full ${rising ? "text-board" : "text-pen"}`} aria-hidden="true">
        {/* A line at the pass mark, so the shape is read against something. */}
        <line x1="0" y1={height * 0.67} x2={width} y2={height * 0.67}
              className="stroke-line" strokeWidth="0.5" strokeDasharray="2 2" />
        <polyline points={points.join(" ")} fill="none" stroke="currentColor"
                  strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        {points.map((point, index) => {
          const [x, y] = point.split(",");
          return <circle key={index} cx={x} cy={y} r="1.4" className="fill-current" />;
        })}
      </svg>
      <p className="mt-1 font-sans text-[13px] text-ink-mute">
        {trend.length} papers · {rising ? "up" : "down"} {Math.abs(Math.round(last - first))} points
        since the first · dashed line is 33%
      </p>
    </div>
  );
}
