import { useEffect, useRef, useState } from "react";
import { PhotoQuestion } from "./PhotoQuestion.jsx";
import { VoiceInput } from "./VoiceInput.jsx";

/**
 * What it does: The question box, pinned within thumb reach at the bottom of the chat.
 * Parameters: loading (boolean), onSend (function), sessionId (string), voiceMode (boolean),
 *   onToggleVoiceMode (function), speechSupported (boolean), subject (string).
 * Returns: JSX composer with a growing textarea, voice button, and send button.
 */
export function Composer({
  loading,
  onSend,
  sessionId,
  voiceMode,
  onToggleVoiceMode,
  speechSupported,
  subject,
}) {
  const [value, setValue] = useState("");
  const areaRef = useRef(null);

  useEffect(() => {
    const el = areaRef.current;
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 150)}px`;
  }, [value]);

  const submit = async (event) => {
    event?.preventDefault?.();
    const text = value.trim();
    if (!text || loading) {
      return;
    }
    setValue("");
    await onSend(text);
  };

  const onKeyDown = (event) => {
    // Enter sends, Shift+Enter starts a new line, which is what a phone keyboard expects.
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form
      onSubmit={submit}
      className="border-t border-line bg-paper/92 px-5 pb-[max(0.9rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur sm:px-8"
    >
      <div className="mx-auto w-full max-w-[1040px]">
        <div className="relative flex items-end gap-2 rounded-2xl border border-line bg-paper-card p-2 shadow-page transition focus-within:border-board-line">
          <textarea
            ref={areaRef}
            rows={1}
            value={value}
            dir="auto"
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={onKeyDown}
            disabled={loading}
            placeholder="Ask anything from your book, in Urdu or English"
            className="max-h-40 flex-1 resize-none bg-transparent px-2.5 py-2 font-read text-[1.02rem] leading-relaxed outline-none placeholder:font-sans placeholder:text-[0.95rem] placeholder:text-ink-mute disabled:opacity-60"
            aria-label="Your question"
          />
          <PhotoQuestion
            subject={subject}
            disabled={loading}
            onPick={(text) => onSend(text)}
          />
          <VoiceInput
            sessionId={sessionId}
            disabled={loading}
            onTranscript={(t) => {
              const text = (t || "").trim();
              if (!text) {
                return;
              }
              // In voice mode the question goes straight through, so nothing is typed.
              if (voiceMode) {
                onSend(text);
                return;
              }
              setValue((prev) => (prev ? `${prev} ${text}` : text));
            }}
          />
          <button
            type="submit"
            disabled={loading || !value.trim()}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-board text-white transition hover:bg-board-deep disabled:cursor-not-allowed disabled:bg-line disabled:text-ink-mute"
            aria-label="Send question"
          >
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M4 12h14M12 5l7 7-7 7" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-[11px] text-ink-mute">
            Every answer names the pages it came from. Check them in your book.
          </p>
          {speechSupported && (
            <button
              type="button"
              onClick={onToggleVoiceMode}
              aria-pressed={voiceMode}
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.14em] transition ${
                voiceMode ? "bg-board text-white" : "bg-board-tint text-board hover:bg-board-line/60"
              }`}
              title="Speak your question and hear the answer read back"
            >
              <span className={`h-1.5 w-1.5 rounded-full ${voiceMode ? "bg-marker" : "bg-board"}`} />
              Voice mode {voiceMode ? "on" : "off"}
            </button>
          )}
        </div>
      </div>
    </form>
  );
}
