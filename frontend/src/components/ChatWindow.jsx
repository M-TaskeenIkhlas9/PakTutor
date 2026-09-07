import { useEffect, useRef } from "react";
import { Composer } from "./Composer.jsx";
import { MessageBubble } from "./MessageBubble.jsx";

/**
 * What it does: The conversation column: transcript, opening state, and the question box.
 * Parameters: sessionId (string), messages (array), loading (boolean), error (string|null),
 *   onSend (function), starters (array), bookLabel (string), speech (object),
 *   voiceMode (boolean), onToggleVoiceMode (function).
 * Returns: JSX chat area that fills the height it is given.
 */
export function ChatWindow({
  sessionId,
  messages,
  loading,
  error,
  onSend,
  starters = [],
  bookLabel,
  speech,
  voiceMode,
  onToggleVoiceMode,
}) {
  const scrollRef = useRef(null);

  // The transcript scrolls, never the page, so the composer stays under the thumb.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) {
      return;
    }
    try {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    } catch {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, loading]);

  const empty = messages.length === 0 && !loading;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={scrollRef} className="rail-scroll min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-[1040px] px-5 py-8 sm:px-8">
          {empty ? (
            <div className="max-w-measure py-6">
              <p className="eyebrow">Class notes</p>
              <h2 className="mt-2 font-sans text-[1.75rem] font-semibold leading-tight tracking-tight text-ink">
                Ask your book anything.
              </h2>
              <p className="mt-2 font-read text-[1.06rem] leading-relaxed text-ink-soft">
                Answers are taken from {bookLabel}, and every one shows the pages it came from,
                so you can read the same lines in print.
              </p>
              <p className="mt-3 font-urdu text-[15px] text-ink-mute" lang="ur" dir="rtl">
                اپنی کتاب سے اردو یا انگریزی میں سوال پوچھیں۔
              </p>

              <div className="mt-8 border-t border-line pt-5">
                <p className="eyebrow mb-3">Start with</p>
                <div className="grid gap-2">
                  {starters.map((s, index) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => onSend(s)}
                      className="group flex items-center gap-3 rounded-xl border border-line bg-paper-card px-4 py-3 text-left transition hover:border-board-line hover:bg-board-tint"
                    >
                      <span className="font-mono text-[10px] text-ink-mute">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="font-read text-[1rem] text-ink">{s}</span>
                      <span className="ml-auto text-ink-mute opacity-0 transition group-hover:opacity-100">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                          <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <>
              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  id={m.id}
                  role={m.role}
                  content={m.content}
                  sources={m.sources}
                  canSpeak={Boolean(speech?.supported) && m.role === "assistant"}
                  speaking={speech?.speakingId === m.id}
                  onSpeak={speech?.speak}
                />
              ))}
              {loading && (
                <div className="mb-10 border-l-2 border-pen/30 pl-5" role="status" aria-live="polite">
                  <p className="flex items-center gap-2 font-read text-[1rem] text-ink-mute">
                    Reading your textbook
                    <span className="flex gap-1">
                      <span className="h-1.5 w-1.5 animate-blink rounded-full bg-board" />
                      <span className="h-1.5 w-1.5 animate-blink rounded-full bg-board [animation-delay:150ms]" />
                      <span className="h-1.5 w-1.5 animate-blink rounded-full bg-board [animation-delay:300ms]" />
                    </span>
                  </p>
                </div>
              )}
            </>
          )}

          {error && (
            <p
              className="mb-6 max-w-measure rounded-xl border border-pen/25 bg-pen-tint px-4 py-3 text-sm text-pen"
              role="alert"
            >
              {error}
            </p>
          )}
        </div>
      </div>

      <Composer
        loading={loading}
        onSend={onSend}
        sessionId={sessionId}
        voiceMode={voiceMode}
        onToggleVoiceMode={onToggleVoiceMode}
        speechSupported={Boolean(speech?.supported)}
      />
    </div>
  );
}
