import { useState } from "react";
import { transcribeVoice } from "../services/api.js";
import { useVoice } from "../hooks/useVoice.js";

/**
 * What it does: Records microphone audio, sends it to /api/voice/transcribe, fills the text field.
 * Parameters: disabled (boolean), onTranscript (function) - called with final transcript string.
 * Returns: JSX mic control with recording + error UI.
 */
export function VoiceInput({ disabled, onTranscript }) {
  const { isRecording, error, startRecording, stopRecording, clearError } = useVoice();
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState(null);

  const combinedError = localError || error;

  const toggle = async () => {
    if (disabled || busy) {
      return;
    }
    try {
      setLocalError(null);
      clearError();
      if (!isRecording) {
        await startRecording();
        return;
      }
      setBusy(true);
      const blob = await stopRecording();
      if (!blob || blob.size < 800) {
        setLocalError("Recording too short or empty — hold the mic for at least 1–2 seconds, then tap again to stop.");
        return;
      }
      try {
        const data = await transcribeVoice(blob);
        onTranscript?.(data?.transcript || "");
      } catch (err) {
        setLocalError(err.message || "Transcription failed.");
      }
    } catch (err) {
      setLocalError(err.message || "Voice input failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        disabled={disabled || busy}
        onClick={toggle}
        className={`inline-flex h-10 w-10 items-center justify-center rounded-xl border transition ${
          isRecording
            ? "border-pen bg-pen/10 text-pen"
            : "border-line bg-paper-card text-ink hover:border-board-line hover:bg-board-tint"
        } disabled:cursor-not-allowed disabled:opacity-50`}
        aria-pressed={isRecording}
        aria-label={isRecording ? "Stop recording and use what I said" : "Ask by voice"}
        title={isRecording ? "Stop and transcribe" : "Ask by voice, Urdu or English"}
      >
        {busy ? (
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-board border-t-transparent" />
        ) : (
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <rect x="9" y="3" width="6" height="11" rx="3" stroke="currentColor" strokeWidth="2" />
            <path d="M5 11a7 7 0 0 0 14 0M12 18v3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        )}
        {isRecording && (
          <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-pen">
            <span className="absolute inset-0 animate-ping rounded-full bg-pen/70" />
          </span>
        )}
      </button>

      {combinedError && (
        <p
          role="status"
          className="absolute bottom-12 right-0 z-20 w-56 rounded-lg border border-pen/25 bg-pen-tint p-2 text-xs text-pen shadow-lift"
        >
          {combinedError}
        </p>
      )}
    </div>
  );
}
