/**
 * What it does: The PakTutor mark — an open book under a crescent, the two things the
 *   product is about: the textbook, and where it comes from.
 * Parameters: size (number) - square size in pixels; onDark (boolean) - sitting on the
 *   green rail, where the accent colour would be far too loud at night.
 * Returns: JSX logo mark.
 */
export function Wordmark({ size = 36, onDark = false }) {
  return (
    <span
      className={`grid shrink-0 place-items-center rounded-xl text-white ${
        onDark ? "bg-white/[0.14]" : "bg-board"
      }`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <svg width={size * 0.62} height={size * 0.62} viewBox="0 0 24 24" fill="none"
           stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 8.5c-1.7-1.6-4-2.2-6.5-2v10c2.5-.2 4.8.4 6.5 2 1.7-1.6 4-2.2 6.5-2v-10c-2.5-.2-4.8.4-6.5 2z" />
        <path d="M12 8.5v12" />
        <path d="M16.8 4.6a2.6 2.6 0 1 0 2.3 3.2" />
      </svg>
    </span>
  );
}
