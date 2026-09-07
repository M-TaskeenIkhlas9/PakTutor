import { SubjectIcon } from "./SubjectIcon.jsx";

/**
 * What it does: One subject to choose, in that subject's own colour.
 * Parameters: subject (object) - slug, label and Urdu name; onSelect (function).
 * Returns: JSX button.
 */
const TONE = {
  physics: "bg-physics-tint text-physics",
  chemistry: "bg-chemistry-tint text-chemistry",
  biology: "bg-biology-tint text-biology",
  mathematics: "bg-mathematics-tint text-mathematics",
};

export function SubjectCard({ subject, onSelect }) {
  return (
    <button
      type="button"
      onClick={() => onSelect(subject.slug)}
      className={`group flex w-full min-w-0 items-center gap-3 rounded-2xl border border-line px-4 py-4 text-left transition hover:-translate-y-0.5 hover:border-board-line hover:shadow-page focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-board ${TONE[subject.slug]}`}
    >
      <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-paper-card/80">
        <SubjectIcon subject={subject.slug} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-sans text-[15px] font-semibold text-ink">{subject.label}</span>
        <span className="block font-urdu text-sm text-ink-mute" lang="ur" dir="rtl">
          {subject.urdu}
        </span>
      </span>
    </button>
  );
}
