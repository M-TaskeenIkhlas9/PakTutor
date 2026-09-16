/**
 * What it does: Draws the marks for the five places a student goes. They are set on one
 *   24-unit grid with a single stroke weight and rounded ends, so the row reads as one
 *   family rather than five clip-art shapes.
 * Parameters: name (string) - which mark; active (boolean) - the one she is on.
 * Returns: JSX icon.
 */
const MARKS = {
  // A house, drawn from the roofline down, with a door rather than a solid block.
  home: (
    <>
      <path d="M3.5 10.6 12 3.8l8.5 6.8" />
      <path d="M5.6 9.2v9.4a1.4 1.4 0 0 0 1.4 1.4h10a1.4 1.4 0 0 0 1.4-1.4V9.2" />
      <path d="M9.9 20v-5.1h4.2V20" />
    </>
  ),
  // An open book: two leaves meeting at the spine, with the text lines suggested.
  study: (
    <>
      <path d="M12 7.4C10.2 5.9 7.8 5.2 4.6 5.4v11.9c3.2-.2 5.6.5 7.4 2 1.8-1.5 4.2-2.2 7.4-2V5.4c-3.2-.2-5.6.5-7.4 2z" />
      <path d="M12 7.4v11.9" />
      <path d="M7.2 9.3h2.4M7.2 12.2h2.4M14.4 9.3h2.4M14.4 12.2h2.4" />
    </>
  ),
  // A tick inside a rounded card: a question answered.
  practice: (
    <>
      <rect x="3.8" y="4.4" width="16.4" height="15.2" rx="2.6" />
      <path d="M8.2 12.1l2.6 2.6 5-5.2" />
    </>
  ),
  // A sheet with its corner turned, and ruled lines: an examination paper.
  // A bound notebook with its ribbon marking the page she left off at.
  notebook: (
    <>
      <path d="M6.4 4h11.2v16H6.4z" />
      <path d="M9.4 4v16" />
      <path d="M12.4 7.6h3.4M12.4 11h3.4" />
      <path d="M14.2 20v-4.4l1.6 1.2 1.6-1.2V20" />
    </>
  ),
  papers: (
    <>
      <path d="M6 3.6h7.6L18.4 8v12.4H6z" />
      <path d="M13.4 3.6V8h5" />
      <path d="M9 12.4h6.2M9 15.8h4.2" />
    </>
  ),
  // A line climbing across a baseline, with the points marked: a record over time.
  progress: (
    <>
      <path d="M4 19.4h16" />
      <path d="M5.6 15.4l4-4.2 3.2 2.8 5.6-6" />
      <circle cx="5.6" cy="15.4" r="1.15" />
      <circle cx="9.6" cy="11.2" r="1.15" />
      <circle cx="12.8" cy="14" r="1.15" />
      <circle cx="18.4" cy="8" r="1.15" />
    </>
  ),
};

export function NavIcon({ name, active = false }) {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={active ? 1.9 : 1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {MARKS[name] || MARKS.home}
    </svg>
  );
}
