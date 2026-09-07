import { NavLink } from "react-router-dom";
import { ThemeToggle } from "./ThemeToggle.jsx";
import { Wordmark } from "./Wordmark.jsx";

/**
 * What it does: The green rail down the left of every working screen. It holds the mark,
 *   the four places a student goes, and the theme control, and stays the same colour in
 *   both themes so the app has one fixed edge to orient by.
 * Parameters: onNavigate (function) - called after a link is followed, to close the
 *   drawer on a phone.
 * Returns: JSX navigation rail.
 */
const LINKS = [
  { to: "/", end: true, label: "Home", icon: "M4 11 12 4l8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z" },
  { to: "/chat", label: "Study", icon: "M4 5.5c2.5-.6 5-.3 7 1v12c-2-1.3-4.5-1.6-7-1zM20 5.5c-2.5-.6-5-.3-7 1v12c2-1.3 4.5-1.6 7-1z" },
  { to: "/quiz", label: "Practice", icon: "M9 11.5l2 2 4.5-4.5M5 4h14v16H5z" },
  { to: "/papers", label: "Papers", icon: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h6M9 16h4" },
  { to: "/progress", label: "Progress", icon: "M4 19h16M7 16V9M12 16V5M17 16v-4" },
];

export function NavRail({ onNavigate }) {
  const link = ({ isActive }) =>
    `flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] font-medium transition ${
      isActive ? "bg-white/15 text-white" : "text-white/70 hover:bg-white/10 hover:text-white"
    }`;

  return (
    <div className="flex h-full min-h-0 flex-col bg-rail px-3 py-4">
      <NavLink to="/" onClick={onNavigate} className="mb-6 flex items-center gap-2.5 px-1">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white/15">
          <Wordmark size={26} />
        </span>
        <span className="font-sans text-[17px] font-bold tracking-tight text-white">PakTutor</span>
      </NavLink>

      <nav className="flex flex-col gap-1" aria-label="Main">
        {LINKS.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} onClick={onNavigate} className={link}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d={item.icon} />
            </svg>
            {item.label}
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto border-t border-white/15 pt-3">
        <div className="flex items-center justify-between gap-2 px-1">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-white/55">Theme</span>
          <ThemeToggle compact onDark />
        </div>
      </div>
    </div>
  );
}
