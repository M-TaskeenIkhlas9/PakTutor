import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "paktutor_theme";
const MODES = ["system", "light", "dark"];

/**
 * What it does: Reads the student's saved theme choice.
 * Parameters: none.
 * Returns: string - "system", "light" or "dark".
 */
function readMode() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return MODES.includes(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

/**
 * What it does: Applies a theme to the document and tells the browser chrome about it.
 * Parameters: mode (string) - "system", "light" or "dark".
 * Returns: string - the theme actually showing right now.
 */
export function applyTheme(mode) {
  const root = document.documentElement;
  if (mode === "system") {
    root.removeAttribute("data-theme");
  } else {
    root.setAttribute("data-theme", mode);
  }

  const dark =
    mode === "dark" ||
    (mode === "system" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);

  // The address bar on a phone should match the page it sits above.
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute("content", dark ? "#101216" : "#0A5540");
  }
  return dark ? "dark" : "light";
}

/**
 * What it does: Holds the theme choice, keeps it saved, and follows the phone when set to system.
 * Parameters: none.
 * Returns: Object with mode, resolved ("light"/"dark"), setMode and cycle.
 */
export function useTheme() {
  const [mode, setModeState] = useState(readMode);
  const [resolved, setResolved] = useState(() => (typeof document === "undefined" ? "light" : applyTheme(readMode())));

  useEffect(() => {
    setResolved(applyTheme(mode));
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      // a blocked store must never break the app
    }
  }, [mode]);

  // While on "system", a change in the phone's own setting should take effect at once.
  useEffect(() => {
    if (mode !== "system" || !window.matchMedia) {
      return undefined;
    }
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setResolved(applyTheme("system"));
    query.addEventListener?.("change", onChange);
    return () => query.removeEventListener?.("change", onChange);
  }, [mode]);

  const setMode = useCallback((next) => {
    setModeState(MODES.includes(next) ? next : "system");
  }, []);

  const cycle = useCallback(() => {
    setModeState((current) => MODES[(MODES.indexOf(current) + 1) % MODES.length]);
  }, []);

  return { mode, resolved, setMode, cycle };
}
