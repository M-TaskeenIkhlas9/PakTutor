import { useState } from "react";
import { NavRail } from "./NavRail.jsx";

/**
 * What it does: The frame every working screen sits in: the green rail on the left, a
 *   header carrying where you are, and the screen itself filling the rest. On a phone
 *   the rail becomes a drawer behind the menu button.
 * Parameters: title (string), subtitle (string), actions (node) - the header;
 *   aside (node) - an optional second column, such as the book's contents;
 *   children (node) - the screen.
 * Returns: JSX application frame.
 */
export function AppShell({ title, subtitle, actions, aside, children }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="flex h-screen [@supports(height:100dvh)]:h-[100dvh] overflow-hidden bg-paper">
      <aside className="hidden w-[230px] shrink-0 lg:block">
        <NavRail />
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 flex lg:hidden" onClick={() => setOpen(false)}>
          <div className="relative w-[260px] max-w-[82%] shadow-lift" onClick={(event) => event.stopPropagation()}>
            <NavRail onNavigate={() => setOpen(false)} />
          </div>
          <div className="flex-1 bg-ink/45" />
        </div>
      )}

      {aside && <div className="hidden w-[290px] shrink-0 border-r border-line bg-paper-card xl:block">{aside}</div>}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-paper-card px-4 py-3">
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="rounded-lg border border-line p-2 text-ink transition hover:bg-board-tint lg:hidden"
            aria-label="Open the menu"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate font-sans text-[15px] font-semibold text-ink">{title}</p>
            {subtitle && <p className="truncate eyebrow">{subtitle}</p>}
          </div>
          {actions}
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
      </main>
    </div>
  );
}
