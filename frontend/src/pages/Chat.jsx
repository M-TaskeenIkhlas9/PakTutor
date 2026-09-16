import { useEffect, useMemo, useRef, useState } from "react";
import { ChatWindow } from "../components/ChatWindow.jsx";
import { QuizModal } from "../components/QuizModal.jsx";
import { AppShell } from "../components/AppShell.jsx";
import { Sidebar } from "../components/Sidebar.jsx";
import { useChat } from "../hooks/useChat.js";
import { useSession } from "../hooks/sessionContext.jsx";
import { useSpeech } from "../hooks/useSpeech.js";
import { useUnits } from "../hooks/useUnits.js";

/**
 * What it does: The study screen. A sidebar of sessions and book contents beside a
 *   full-height conversation.
 * Parameters: none.
 * Returns: JSX layout for /chat.
 */
const SUBJECT_LABELS = {
  physics: "Physics",
  chemistry: "Chemistry",
  biology: "Biology",
  mathematics: "Mathematics",
};

export function Chat() {
  const { sessionId } = useSession();
  const {
    messages,
    loading,
    error,
    subject,
    setSubject,
    grade,
    setGrade,
    sendUserMessage,
    clearChat,
    clearError,
    conversationId,
    openConversation,
  } = useChat(sessionId);
  const { units, loading: unitsLoading } = useUnits(subject, grade);
  const speech = useSpeech();

  const [voiceMode, setVoiceMode] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [quizOpen, setQuizOpen] = useState(false);
  const [quizTopic, setQuizTopic] = useState("");
  const [sessionsKey, setSessionsKey] = useState(0);
  const spokenRef = useRef(null);
  const lastConversationRef = useRef(null);

  const bookLabel = `your Class ${grade} ${SUBJECT_LABELS[subject] || subject} textbook`;

  // In voice mode the newest answer is read aloud once, as soon as it arrives.
  useEffect(() => {
    if (!voiceMode || loading || !speech.supported) {
      return;
    }
    const last = messages[messages.length - 1];
    if (last && last.role === "assistant" && spokenRef.current !== last.id) {
      spokenRef.current = last.id;
      speech.speak(last.id, last.content);
    }
  }, [messages, loading, voiceMode, speech]);

  useEffect(() => {
    if (!voiceMode) {
      speech.stop();
    }
  }, [voiceMode, speech]);

  // A new saved session should appear in the sidebar without a manual refresh.
  useEffect(() => {
    if (conversationId && conversationId !== lastConversationRef.current) {
      lastConversationRef.current = conversationId;
      setSessionsKey((n) => n + 1);
    }
  }, [conversationId]);

  // What she is offered before she has typed anything. A maths book has exercises, not
  // "numericals", and a student who finds maths hard needs the first tap to be the easy
  // one — a single question worked slowly, not a whole unit explained.
  const starters = useMemo(() => {
    const unit = units[0]?.unit ?? 1;
    if (subject === "mathematics") {
      return [
        `Solve exercise ${unit}.1 question 1, step by step`,
        `Explain unit ${unit} in simple words`,
        `Give me a question from unit ${unit} to practise`,
      ];
    }
    return [
      `Explain unit ${unit} in simple words`,
      `Unit ${unit} MCQs with answers`,
      `Unit ${unit} numericals solved`,
    ];
  }, [units, subject]);

  const startQuiz = (topic) => {
    clearError();
    setQuizTopic(topic);
    setQuizOpen(true);
  };

  const sidebar = (
    <Sidebar
      sessionId={sessionId}
      subject={subject}
      onSubjectChange={setSubject}
      grade={grade}
      onGradeChange={setGrade}
      units={units}
      unitsLoading={unitsLoading}
      onAskUnit={sendUserMessage}
      activeConversationId={conversationId}
      sessionsRefreshKey={sessionsKey}
      onOpenConversation={openConversation}
      onNewChat={clearChat}
      onCloseMobile={() => setMenuOpen(false)}
    />
  );

  return (
    <>
      <AppShell
      title={`${SUBJECT_LABELS[subject] || subject} · Class ${grade}`}
      subtitle={`National Book Foundation · ${units.length} units`}
      aside={sidebar}
      actions={
        <button
          type="button"
          onClick={() => startQuiz(`class ${grade} ${subject}`)}
          className="btn-quiet shrink-0 text-xs"
        >
          Quiz me
        </button>
      }
    >
      <div className="flex h-full min-h-0 flex-col">
        <ChatWindow
          sessionId={sessionId}
          messages={messages}
          loading={loading}
          error={error}
          onSend={sendUserMessage}
          starters={starters}
          bookLabel={bookLabel}
          speech={speech}
          voiceMode={voiceMode}
          onToggleVoiceMode={() => setVoiceMode((v) => !v)}
          subject={subject}
          grade={grade}
        />
        </div>
      </AppShell>

      <QuizModal
        open={quizOpen}
        onClose={() => setQuizOpen(false)}
        sessionId={sessionId}
        subject={subject}
        grade={grade}
        topic={quizTopic}
        difficulty="medium"
        onEvaluated={() => setSessionsKey((n) => n + 1)}
      />
    </>
  );
}
