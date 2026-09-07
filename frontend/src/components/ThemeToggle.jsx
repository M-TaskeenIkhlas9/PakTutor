import { useTheme } from "../hooks/useTheme.js";

/**
 * What it does: Switches between daylight, night, and following the phone's own setting.
 * Parameters: compact (boolean) - icon only, for the top bar; onDark (boolean) - sitting on the green rail.
 * Returns: JSX theme control.
 */
const OPTIONS = [
  {
    key: "light",
    label: "Day",
    icon: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4" />
      </>
    ),
  },
  {
    key: "dark",
    label: "Night",
    icon: <path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z" />,
  },
  {
    key: "system",
    label: "Auto",
    icon: (
      <>
        <rect x="3" y="4" width="18" height="13" rx="2" />
        <path d="M8 20h8" />
      </>
    ),
  },
];

export function ThemeToggle({ compact = false, onDark = false }) {
  const { mode, cycle, setMode } = useTheme();

  if (compact) {
    const current = OPTIONS.find((o) => o.key === mode) || OPTIONS[2];
    return (
      <button
        type="button"
        onClick={cycle}
        className={
          onDark
            ? "rounded-lg border border-white/25 p-2 text-white/75 transition hover:border-white/50 hover:text-white"
            : "rounded-lg border border-line p-2 text-ink-mute transition hover:border-board-line hover:text-ink"
        }
        title={`Theme: ${current.label}. Tap to change.`}
        aria-label={`Theme: ${current.label}. Tap to change.`}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
             strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {current.icon}
        </svg>
      </button>
    );
  }

  return (
    <div className="inline-flex rounded-lg border border-line bg-paper-card p-0.5" role="radiogroup" aria-label="Theme">
      {OPTIONS.map((option) => {
        const active = mode === option.key;
        return (
          <button
            key={option.key}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => setMode(option.key)}
            title={option.label}
            className={`flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-semibold transition ${
              active ? "bg-board text-white" : "text-ink-mute hover:text-ink"
            }`}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                 strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {option.icon}
            </svg>
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
