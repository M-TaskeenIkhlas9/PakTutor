import { useState } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

/**
 * What it does: Shows the textbook pages an answer came from, so the student sees the diagram.
 * Parameters: sources (array of source items from /api/chat).
 * Returns: JSX page thumbnails that stack in the margin, with a full-page viewer on tap.
 */
export function PageFigures({ sources = [] }) {
  // The answer names the pages it drew on. Showing the others beside it implies the
  // answer came from them, which is how an unrelated page ends up looking like a source.
  const cited = sources.filter((s) => s?.cited);
  const shown = cited.length ? cited : sources;
  const [open, setOpen] = useState(null);

  const pages = Array.from(
    new Map(
      shown.filter((s) => s?.page && s?.source_file).map((s) => [`${s.source_file}-${s.page}`, s]),
    ).values(),
  ).slice(0, 3);

  if (!pages.length) {
    return null;
  }

  const url = (s, width) =>
    `${API_BASE}/api/page-image?source_file=${encodeURIComponent(s.source_file)}&page=${s.page}&width=${width}`;

  return (
    <div>
      <p className="eyebrow mb-2 xl:hidden">Pages from your book</p>
      <div className="scroll-x xl:block xl:space-y-2 xl:overflow-visible">
        {pages.map((s) => (
          <button
            key={`${s.source_file}-${s.page}`}
            type="button"
            onClick={() => setOpen(s)}
            className="group block w-[124px] shrink-0 overflow-hidden rounded-lg border border-line bg-paper-card transition hover:border-board-line xl:w-full"
            title={`Open page ${s.page}`}
          >
            <img
              src={url(s, 420)}
              alt={`Page ${s.page} of your textbook`}
              loading="lazy"
              className="page-scan h-36 w-full object-cover object-top xl:h-40"
            />
            <span className="flex items-center justify-between border-t border-line px-2 py-1 font-mono text-[10px] text-ink-mute">
              <span>p.{s.page}</span>
              <span className="opacity-0 transition group-hover:opacity-100">open</span>
            </span>
          </button>
        ))}
      </div>

      {open && (
        <div
          className="fixed inset-0 z-50 flex flex-col bg-ink/85 p-3 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label={`Page ${open.page}`}
          onClick={() => setOpen(null)}
        >
          <div className="mb-2 flex items-center justify-between text-paper">
            <p className="font-mono text-xs">
              {open.source_file} · page {open.page}
            </p>
            <button type="button" className="rounded-lg bg-paper/15 px-3 py-1.5 text-sm font-semibold">
              Close
            </button>
          </div>
          <div className="flex-1 overflow-auto rounded-xl bg-paper">
            <img
              src={url(open, 1400)}
              alt={`Page ${open.page} of your textbook, full size`}
              className="mx-auto w-full max-w-3xl"
            />
          </div>
        </div>
      )}
    </div>
  );
}
