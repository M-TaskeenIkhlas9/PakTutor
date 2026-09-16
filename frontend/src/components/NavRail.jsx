import { NavLink } from "react-router-dom";
import { NavIcon } from "./NavIcon.jsx";
import { SubjectIcon } from "./SubjectIcon.jsx";
import { ThemeToggle } from "./ThemeToggle.jsx";
import { Wordmark } from "./Wordmark.jsx";
import { useSession } from "../hooks/sessionContext.jsx";

/**
 * What it does: The green rail down the left of every working screen. It holds the mark,
 *   the five places a student goes, and the book she is in. It keeps its own dark green
 *   in both themes so the app has one fixed edge to orient by.
 * Parameters: onNavigate (function) - called after a link is followed, to close the
 *   drawer on a phone.
 * Returns: JSX navigation rail.
 */
const LINKS = [
  { to: "/", end: true, label: "Home", icon: "home", note: "Pick your book" },
  { to: "/chat", label: "Study", icon: "study", note: "Ask your textbook" },
  { to: "/quiz", label: "Practice", icon: "practice", note: "Five quick questions" },
  { to: "/papers", label: "Papers", icon: "papers", note: "Sit a board paper" },
  { to: "/notes", label: "Notebook", icon: "notebook", note: "Your mistakes and notes" },
  { to: "/progress", label: "Progress", icon: "progress", note: "See how you are doing" },
];

const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

export function NavRail({ onNavigate }) {
  const { subject, grade } = useSession();

  return (
    <div className="flex h-full min-h-0 flex-col bg-rail">
      {onNavigate && (
        <button
          type="button"
          onClick={onNavigate}
          aria-label="Close the menu"
          className="absolute right-3 top-4 rounded-lg p-2 text-white/60 transition hover:bg-white/10 hover:text-white lg:hidden"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      )}
      <NavLink
        to="/"
        onClick={onNavigate}
        className="flex items-center gap-3 px-4 pb-5 pt-5 transition hover:opacity-90"
      >
        <Wordmark size={38} onDark />
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block font-sans text-[17px] font-bold tracking-tight text-white">PakTutor</span>
          <span className="block font-mono text-[9.5px] uppercase tracking-[0.16em] text-white/55">
            Federal Board
          </span>
        </span>
      </NavLink>

      {/* On a short phone screen the list must be able to scroll, or the book chip and
          the theme control at the foot are cut off. */}
      <nav className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto px-2.5" aria-label="Main">
        {LINKS.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} onClick={onNavigate}>
            {({ isActive }) => (
              <span
                className={`relative flex items-center gap-3 rounded-xl py-2.5 pl-3.5 pr-3 transition ${
                  isActive ? "bg-white/[0.14] text-white" : "text-white/65 hover:bg-white/[0.07] hover:text-white"
                }`}
              >
                {/* A tab against the rail's own edge, so it reads as "you are here"
                    rather than a stray mark floating beside the pill. */}
                <span
                  className={`absolute -left-2.5 top-1/2 h-6 w-1 -translate-y-1/2 rounded-r-full bg-white transition-opacity ${
                    isActive ? "opacity-100" : "opacity-0"
                  }`}
                />
                <NavIcon name={item.icon} active={isActive} />
                <span className="min-w-0">
                  <span className="block font-sans text-[14.5px] font-semibold leading-tight">
                    {item.label}
                  </span>
                  <span
                    className={`block truncate font-sans text-[11.5px] leading-tight ${
                      isActive ? "text-white/65" : "text-white/40"
                    }`}
                  >
                    {item.note}
                  </span>
                </span>
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="shrink-0 px-2.5 pb-3 pt-2">
        {/* Which book she is in, so the rail answers it without her opening a menu. */}
        <div className="mb-2 flex items-center gap-2.5 rounded-xl bg-white/[0.07] px-3 py-2.5">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/10 text-white">
            <SubjectIcon subject={subject} size={17} />
          </span>
          <span className="min-w-0 leading-tight">
            <span className="block truncate font-sans text-[13.5px] font-semibold text-white">
              {SUBJECT_LABELS[subject] || subject}
            </span>
            <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-white/50">
              Class {grade}
            </span>
          </span>
        </div>

        <div className="flex items-center justify-between gap-2 rounded-xl px-3 py-1.5">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-white/45">Theme</span>
          <ThemeToggle compact onDark />
        </div>
      </div>
    </div>
  );
}
