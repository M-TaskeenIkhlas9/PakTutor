import { useCallback, useRef, useState } from "react";

/**
 * What it does: Wraps MediaRecorder lifecycle for short voice clips (webm/wav) with error handling.
 * Parameters: none.
 * Returns: Recording state, last error string, and start/stop/clear helpers.
 */
export function useVoice() {
  const [isRecording, setIsRecording] = useState(false);
  const [error, setError] = useState(null);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);

  const clearError = useCallback(() => setError(null), []);

  const startRecording = useCallback(async () => {
    try {
      setError(null);
      chunksRef.current = [];
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };
      // Timeslice so browsers reliably emit audio chunks before stop().
      recorder.start(250);
      setIsRecording(true);
    } catch (err) {
      setIsRecording(false);
      setError(err.message || "Microphone permission denied or unavailable.");
    }
  }, []);

  const stopRecording = useCallback(async () => {
    const recorder = mediaRecorderRef.current;
    if (!recorder) {
      setIsRecording(false);
      return null;
    }
    try {
      await new Promise((resolve, reject) => {
        recorder.onerror = (e) => reject(e.error || new Error("Recording error"));
        recorder.onstop = () => {
          try {
            recorder.stream.getTracks().forEach((t) => t.stop());
          } catch {
            // ignore track stop errors
          }
          resolve();
        };
        try {
          if (recorder.state === "recording") {
            recorder.requestData();
          }
          recorder.stop();
        } catch (err) {
          reject(err);
        }
      });
      const blobType = recorder.mimeType || "audio/webm";
      const blob = new Blob(chunksRef.current, { type: blobType });
      chunksRef.current = [];
      mediaRecorderRef.current = null;
      setIsRecording(false);
      return blob;
    } catch (err) {
      setIsRecording(false);
      setError(err.message || "Failed to stop recording.");
      return null;
    }
  }, []);

  return { isRecording, error, startRecording, stopRecording, clearError };
}
