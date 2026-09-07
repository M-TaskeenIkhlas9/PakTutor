import { useCallback, useEffect, useRef, useState } from "react";
import { sendMessage } from "../services/api.js";
import { useSession } from "./sessionContext.jsx";

function newId() {
  try {
    if (globalThis.crypto?.randomUUID) {
      return globalThis.crypto.randomUUID();
    }
  } catch {
    // ignore
  }
  return `m_${Date.now()}_${Math.random().toString(16).slice(2)}`;
}

/**
 * What it does: Manages chat messages, subject selection, and RAG send flow for the tutoring UI.
 * Parameters: sessionId (string) - persisted student session key from SessionProvider.
 * Returns: Object with messages state, loading/error flags, subject controls, class controls, and sendUserMessage().
 */
const HISTORY_KEY = "paktutor_chat";
const HISTORY_LIMIT = 40;

/**
 * What it does: Reads the saved conversation for one book.
 * Parameters: subject (string), grade (number).
 * Returns: array of messages, empty when nothing is stored.
 */
function readHistory(subject, grade) {
  try {
    const all = JSON.parse(localStorage.getItem(HISTORY_KEY) || "{}");
    const stored = all[`${subject}-${grade}`];
    return Array.isArray(stored) ? stored : [];
  } catch {
    return [];
  }
}

/**
 * What it does: Saves the conversation so a refresh does not lose the student's work.
 * Parameters: subject (string), grade (number), messages (array).
 * Returns: None.
 */
function writeHistory(subject, grade, messages) {
  try {
    const all = JSON.parse(localStorage.getItem(HISTORY_KEY) || "{}");
    all[`${subject}-${grade}`] = messages.slice(-HISTORY_LIMIT);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(all));
  } catch {
    // a full or blocked store must never break the chat
  }
}

export function useChat(sessionId) {
  const { grade, setGrade, subject, setSubject } = useSession();
  const [messages, setMessages] = useState(() => readHistory("physics", 9));
  const [conversationId, setConversationId] = useState(null);
  // Only an explicit "New chat" may store an empty thread. Without this guard the save
  // effect can run before the load effect's state lands and quietly erase the history.
  const clearedRef = useRef(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Each book keeps its own thread, so switching subject or class shows that book's history.
  useEffect(() => {
    setMessages(readHistory(subject, grade));
    setConversationId(null);
    setError(null);
  }, [subject, grade]);

  useEffect(() => {
    if (messages.length === 0 && !clearedRef.current) {
      return;
    }
    writeHistory(subject, grade, messages);
    clearedRef.current = false;
  }, [subject, grade, messages]);

  const clearChat = useCallback(() => {
    clearedRef.current = true;
    setMessages([]);
    setConversationId(null);
    writeHistory(subject, grade, []);
  }, [subject, grade]);

  /**
   * Loads a saved session back into the chat so the student can carry on where they stopped.
   */
  const openConversation = useCallback((conversation) => {
    if (!conversation) {
      return;
    }
    setMessages(
      (conversation.messages || []).map((m, index) => ({
        id: `saved-${conversation.id}-${index}`,
        role: m.role,
        content: m.content,
        sources: m.sources || [],
      })),
    );
    setConversationId(conversation.id);
    setError(null);
  }, []);

  const sendUserMessage = useCallback(
    async (text) => {
      const trimmed = (text || "").trim();
      if (!trimmed) {
        return;
      }
      try {
        setError(null);
        setLoading(true);
        setMessages((prev) => [...prev, { id: newId(), role: "user", content: trimmed }]);
        const data = await sendMessage(trimmed, subject, sessionId, grade, conversationId);
        if (data?.conversation_id) {
          setConversationId(data.conversation_id);
        }
        setMessages((prev) => [
          ...prev,
          {
            id: newId(),
            role: "assistant",
            content: data?.answer ?? "",
            sources: Array.isArray(data?.sources) ? data.sources : [],
          },
        ]);
      } catch (err) {
        setError(err.message || "Chat request failed.");
        setMessages((prev) => [
          ...prev,
          {
            id: newId(),
            role: "assistant",
            content: "Sorry — something went wrong. Please try again.",
            sources: [],
          },
        ]);
      } finally {
        setLoading(false);
      }
    },
    [sessionId, subject, grade, conversationId],
  );

  return {
    messages,
    loading,
    error,
    subject,
    setSubject,
    grade,
    setGrade,
    clearChat,
    conversationId,
    openConversation,
    sendUserMessage,
    clearError: () => setError(null),
  };
}
