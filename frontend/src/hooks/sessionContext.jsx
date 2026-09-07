import { createContext, useContext, useEffect, useMemo, useState } from "react";

const STORAGE_KEY = "paktutor_session_id";
const GRADE_KEY = "paktutor_grade";
const SUBJECT_KEY = "paktutor_subject";
const DEFAULT_GRADE = 9;
const DEFAULT_SUBJECT = "physics";
const SUBJECTS = ["physics", "chemistry", "biology", "mathematics"];

/**
 * What it does: Creates a fallback session id when crypto.randomUUID is not available.
 * Parameters: none.
 * Returns: string - pseudo-random session key.
 */
function createSessionId() {
  try {
    if (globalThis.crypto?.randomUUID) {
      return globalThis.crypto.randomUUID();
    }
  } catch {
    // ignore
  }
  return `sess_${Date.now()}_${Math.random().toString(16).slice(2)}`;
}

/**
 * What it does: Loads a session id from localStorage or initializes a new persisted id.
 * Parameters: none.
 * Returns: string - stable session id for tracker APIs.
 */
function readInitialSessionId() {
  try {
    let id = localStorage.getItem(STORAGE_KEY);
    if (!id) {
      id = createSessionId();
      localStorage.setItem(STORAGE_KEY, id);
    }
    return id;
  } catch {
    return createSessionId();
  }
}

/**
 * What it does: Reads the student's saved class, defaulting to class 9.
 * Parameters: none.
 * Returns: number - 9 or 10.
 */
function readInitialGrade() {
  try {
    const stored = Number(localStorage.getItem(GRADE_KEY));
    return stored === 9 || stored === 10 ? stored : DEFAULT_GRADE;
  } catch {
    return DEFAULT_GRADE;
  }
}

/**
 * What it does: Reads the subject the student last studied.
 * Parameters: none.
 * Returns: string - one of the four subject slugs.
 */
function readInitialSubject() {
  try {
    const stored = localStorage.getItem(SUBJECT_KEY);
    return SUBJECTS.includes(stored) ? stored : DEFAULT_SUBJECT;
  } catch {
    return DEFAULT_SUBJECT;
  }
}

const SessionContext = createContext({
  sessionId: "",
  setSessionId: () => {},
  grade: DEFAULT_GRADE,
  setGrade: () => {},
  subject: DEFAULT_SUBJECT,
  setSubject: () => {},
});

/**
 * What it does: Reads the PakTutor session context for API calls.
 * Parameters: none.
 * Returns: Object with sessionId, setSessionId, grade (9 or 10), and setGrade.
 */
export function useSession() {
  return useContext(SessionContext);
}

/**
 * What it does: Persists sessionId to localStorage and provides it to the React tree.
 * Parameters: children (ReactNode) - nested app routes.
 * Returns: JSX provider wrapper.
 */
export function SessionProvider({ children }) {
  const [sessionId, setSessionId] = useState(readInitialSessionId);
  const [grade, setGrade] = useState(readInitialGrade);
  const [subject, setSubject] = useState(readInitialSubject);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, sessionId);
    } catch {
      // ignore private mode restrictions
    }
  }, [sessionId]);

  useEffect(() => {
    try {
      localStorage.setItem(GRADE_KEY, String(grade));
    } catch {
      // ignore private mode restrictions
    }
  }, [grade]);

  useEffect(() => {
    try {
      localStorage.setItem(SUBJECT_KEY, subject);
    } catch {
      // ignore private mode restrictions
    }
  }, [subject]);

  const value = useMemo(
    () => ({ sessionId, setSessionId, grade, setGrade, subject, setSubject }),
    [sessionId, grade, subject],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
