import { NavLink } from "react-router-dom";
import { ThemeToggle } from "./ThemeToggle.jsx";
import { Wordmark } from "./Wordmark.jsx";

/**
 * What it does: The top bar: the mark and its promise on the left, the places a student
 *   goes in the middle, and the theme control on the right.
 * Parameters: none.
 * Returns: JSX navigation bar.
 */
const LINKS = [
  { to: "/", label: "Home", end: true },
  { to: "/chat", label: "Study" },
  { to: "/quiz", label: "Practice" },
  { to: "/papers", label: "Papers" },
  { to: "/progress", label: "Progress" },
];

export function Navbar() {
  const link = ({ isActive }) =>
    `rounded-lg px-3 py-1.5 text-[15px] font-medium transition ${
      isActive ? "bg-board-tint text-board" : "text-ink-soft hover:text-ink"
    }`;

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-paper-card/92 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3 sm:px-8">
        <NavLink to="/" className="flex items-center gap-2.5">
          <Wordmark size={36} />
          <span className="leading-tight">
            <span className="block font-sans text-[17px] font-bold tracking-tight text-ink">PakTutor</span>
            <span className="hidden font-sans text-[11px] text-ink-mute sm:block">
              Your textbook. Your tutor. Your success.
            </span>
          </span>
        </NavLink>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {LINKS.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className={link}>
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <nav className="flex items-center gap-1 md:hidden" aria-label="Main">
            {LINKS.slice(1).map((item) => (
              <NavLink key={item.to} to={item.to} className={link}>
                {item.label}
              </NavLink>
            ))}
          </nav>
          <ThemeToggle compact />
        </div>
      </div>
    </header>
  );
}
