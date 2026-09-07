/**
 * What it does: Draws the graph a tutor would sketch on paper: axes, a curve, and the labels
 *   that make it readable.
 * Parameters: spec (object) - { title, xLabel, yLabel, series: [{ label, points: [[x,y],…] }],
 *   annotations: [{ x, y, text }] }.
 * Returns: JSX inline SVG chart.
 *
 * Physics and maths answers turn on relationships between two quantities, and a distance-time
 * or force-extension graph explains in one look what a paragraph struggles to say. The chart is
 * drawn as plain SVG so it costs no library and scales on a phone.
 */
const WIDTH = 560;
const HEIGHT = 320;
const PAD = { top: 26, right: 22, bottom: 44, left: 56 };

const SERIES_COLORS = ["#0A5540", "#B3402F", "#7C8783"];

/**
 * What it does: Builds a linear scale from data range to pixels.
 * Parameters: min (number), max (number), a (number), b (number) - pixel range.
 * Returns: function mapping a value to a pixel position.
 */
function scale(min, max, a, b) {
  const span = max - min || 1;
  return (value) => a + ((value - min) / span) * (b - a);
}

/**
 * What it does: Rounds an axis bound outward to a readable number.
 * Parameters: value (number), up (boolean).
 * Returns: number.
 */
function nice(value, up) {
  if (value === 0) {
    return 0;
  }
  const magnitude = Math.pow(10, Math.floor(Math.log10(Math.abs(value))));
  const scaled = value / magnitude;
  const rounded = up ? Math.ceil(scaled) : Math.floor(scaled);
  return rounded * magnitude;
}

export function GraphBlock({ spec }) {
  const series = (spec?.series || []).filter((s) => Array.isArray(s?.points) && s.points.length > 1);
  if (!series.length) {
    return null;
  }

  const xs = series.flatMap((s) => s.points.map((p) => Number(p[0])));
  const ys = series.flatMap((s) => s.points.map((p) => Number(p[1])));
  const xMin = nice(Math.min(0, ...xs), false);
  const xMax = nice(Math.max(...xs), true);
  const yMin = nice(Math.min(0, ...ys), false);
  const yMax = nice(Math.max(...ys), true);

  const x = scale(xMin, xMax, PAD.left, WIDTH - PAD.right);
  const y = scale(yMin, yMax, HEIGHT - PAD.bottom, PAD.top);

  const ticks = (min, max) => {
    const step = (max - min) / 4 || 1;
    return [0, 1, 2, 3, 4].map((i) => min + step * i);
  };
  const format = (value) =>
    Math.abs(value) >= 1000 || (Math.abs(value) < 0.01 && value !== 0)
      ? value.toExponential(1)
      : String(Math.round(value * 100) / 100);

  return (
    <figure className="my-5 overflow-x-auto rounded-xl border border-line bg-paper-card p-3">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        width="100%"
        role="img"
        aria-label={spec?.title || "Graph"}
        className="mx-auto block max-w-full"
      >
        {ticks(yMin, yMax).map((value) => (
          <g key={`gy${value}`}>
            <line
              x1={PAD.left}
              x2={WIDTH - PAD.right}
              y1={y(value)}
              y2={y(value)}
              stroke="#E4E0D6"
              strokeWidth="1"
            />
            <text x={PAD.left - 8} y={y(value) + 4} textAnchor="end" fontSize="11" fill="#7C8783" fontFamily="JetBrains Mono, monospace">
              {format(value)}
            </text>
          </g>
        ))}

        {ticks(xMin, xMax).map((value) => (
          <text
            key={`gx${value}`}
            x={x(value)}
            y={HEIGHT - PAD.bottom + 18}
            textAnchor="middle"
            fontSize="11"
            fill="#7C8783"
            fontFamily="JetBrains Mono, monospace"
          >
            {format(value)}
          </text>
        ))}

        <line x1={PAD.left} x2={WIDTH - PAD.right} y1={y(yMin)} y2={y(yMin)} stroke="#141A17" strokeWidth="1.5" />
        <line x1={x(xMin)} x2={x(xMin)} y1={PAD.top} y2={HEIGHT - PAD.bottom} stroke="#141A17" strokeWidth="1.5" />

        {series.map((s, index) => (
          <polyline
            key={s.label || index}
            fill="none"
            stroke={SERIES_COLORS[index % SERIES_COLORS.length]}
            strokeWidth="2.4"
            strokeLinejoin="round"
            strokeLinecap="round"
            points={s.points.map((p) => `${x(Number(p[0]))},${y(Number(p[1]))}`).join(" ")}
          />
        ))}

        {(spec?.annotations || []).map((a, index) => (
          <g key={`a${index}`}>
            <circle cx={x(Number(a.x))} cy={y(Number(a.y))} r="3.5" fill="#B3402F" />
            <text
              x={x(Number(a.x)) + 7}
              y={y(Number(a.y)) - 7}
              fontSize="11"
              fill="#B3402F"
              fontFamily="Schibsted Grotesk, sans-serif"
            >
              {a.text}
            </text>
          </g>
        ))}

        <text
          x={(PAD.left + WIDTH - PAD.right) / 2}
          y={HEIGHT - 8}
          textAnchor="middle"
          fontSize="12"
          fill="#3D4642"
          fontFamily="Schibsted Grotesk, sans-serif"
        >
          {spec?.xLabel || "x"}
        </text>
        <text
          x={-(PAD.top + HEIGHT - PAD.bottom) / 2}
          y={16}
          textAnchor="middle"
          fontSize="12"
          fill="#3D4642"
          fontFamily="Schibsted Grotesk, sans-serif"
          transform="rotate(-90)"
        >
          {spec?.yLabel || "y"}
        </text>
      </svg>

      {series.length > 1 && (
        <div className="mt-2 flex flex-wrap justify-center gap-4">
          {series.map((s, index) => (
            <span key={s.label || index} className="flex items-center gap-1.5 font-mono text-[11px] text-ink-mute">
              <span
                className="inline-block h-2 w-4 rounded-sm"
                style={{ background: SERIES_COLORS[index % SERIES_COLORS.length] }}
              />
              {s.label || `series ${index + 1}`}
            </span>
          ))}
        </div>
      )}

      {spec?.title && (
        <figcaption className="mt-2 text-center font-read text-sm text-ink-mute">{spec.title}</figcaption>
      )}
    </figure>
  );
}
