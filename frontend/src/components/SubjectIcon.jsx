/**
 * What it does: Draws the mark for one subject — an atom, a flask, a leaf, a pi.
 *   Each subject keeps its own colour so a student recognises their book by sight
 *   before they read its name, the way a shelf of exercise books works.
 * Parameters: subject (string) - physics, chemistry, biology or mathematics.
 * Returns: JSX icon.
 */
const PATHS = {
  physics: (
    <>
      <circle cx="12" cy="12" r="2.4" />
      <ellipse cx="12" cy="12" rx="10" ry="4.4" />
      <ellipse cx="12" cy="12" rx="10" ry="4.4" transform="rotate(60 12 12)" />
      <ellipse cx="12" cy="12" rx="10" ry="4.4" transform="rotate(120 12 12)" />
    </>
  ),
  chemistry: (
    <>
      <path d="M9.5 3v5.2L4.6 17a2.4 2.4 0 0 0 2.1 3.6h10.6a2.4 2.4 0 0 0 2.1-3.6L14.5 8.2V3" />
      <path d="M8 3h8M7.4 14.5h9.2" />
    </>
  ),
  biology: (
    <>
      <path d="M11 21c-4.5-3.5-6-8-4.5-13C11 6.5 17 5 20.5 3c1 6-1 12-5.5 14.5-1.6.9-3 1.4-4 1.5z" />
      <path d="M6.5 21c1.5-5 4.5-8.5 8.5-11" />
    </>
  ),
  mathematics: (
    <>
      <path d="M4 7h16" />
      <path d="M9.5 7v13" />
      <path d="M16.5 7c0 5 .6 9.5 1.6 13" />
    </>
  ),
};

export function SubjectIcon({ subject, size = 22 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {PATHS[subject] || PATHS.physics}
    </svg>
  );
}
