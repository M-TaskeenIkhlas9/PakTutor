import { useCallback, useEffect, useRef, useState } from "react";
import { isRomanUrdu, isUrdu, toSpeech } from "../lib/text.js";

/**
 * What it does: Reads an answer aloud using the voice built into the student's device.
 * Parameters: none.
 * Returns: Object with supported flag, speakingId, speak(id, text) and stop().
 *
 * This uses the browser's own speech engine, so it costs nothing, needs no key, and keeps
 * working offline. Android and iOS both ship Urdu or Hindi voices that read Urdu acceptably;
 * where no such voice exists we fall back to the default and say so.
 */
export function useSpeech() {
  const [supported, setSupported] = useState(false);
  const [speakingId, setSpeakingId] = useState(null);
  const [voices, setVoices] = useState([]);
  const utteranceRef = useRef(null);

  useEffect(() => {
    const synth = typeof window !== "undefined" ? window.speechSynthesis : null;
    if (!synth) {
      return undefined;
    }
    setSupported(true);

    const load = () => setVoices(synth.getVoices() || []);
    load();
    synth.addEventListener?.("voiceschanged", load);
    return () => {
      synth.removeEventListener?.("voiceschanged", load);
      synth.cancel();
    };
  }, []);

  const pickVoice = useCallback(
    (text) => {
      const byLang = (prefix) => voices.find((v) => (v.lang || "").toLowerCase().startsWith(prefix));
      if (isUrdu(text)) {
        // Urdu first; Hindi shares the phonology closely enough to be understood.
        return byLang("ur") || byLang("hi") || null;
      }
      if (isRomanUrdu(text)) {
        // Urdu in English letters: an Indian English voice reads it far closer to right
        // than an American one, and a Hindi voice usually cannot read Latin script.
        return byLang("en-in") || byLang("en-gb") || byLang("en") || null;
      }
      return byLang("en-in") || byLang("en-gb") || byLang("en") || null;
    },
    [voices],
  );

  // Reading Urdu script aloud with an English voice produces nonsense, so it is worth
  // telling the student rather than letting them think the app is broken.
  const missingUrduVoice = useCallback(
    (text) => isUrdu(text) && !voices.some((v) => /^(ur|hi)/i.test(v.lang || "")),
    [voices],
  );

  const stop = useCallback(() => {
    try {
      window.speechSynthesis?.cancel();
    } catch {
      // nothing to cancel
    }
    setSpeakingId(null);
  }, []);

  // Written and spoken are different languages: toSpeech turns headings, LaTeX, symbols
  // and citation lines into words a teacher would actually say.
  const speakableText = useCallback((raw) => toSpeech(raw), []);

  const speak = useCallback(
    (id, text) => {
      const synth = window.speechSynthesis;
      if (!synth) {
        return;
      }
      if (speakingId === id) {
        stop();
        return;
      }
      synth.cancel();

      const content = speakableText(text);
      if (!content) {
        return;
      }
      const utterance = new SpeechSynthesisUtterance(content);
      const voice = pickVoice(text);
      if (voice) {
        utterance.voice = voice;
        utterance.lang = voice.lang;
      } else if (isUrdu(text)) {
        utterance.lang = "ur-PK";
      } else if (isRomanUrdu(text)) {
        utterance.lang = "en-IN";
      }
      utterance.rate = 0.95;
      utterance.pitch = 1;
      utterance.onend = () => setSpeakingId(null);
      utterance.onerror = () => setSpeakingId(null);
      utteranceRef.current = utterance;
      setSpeakingId(id);
      synth.speak(utterance);
    },
    [pickVoice, speakableText, speakingId, stop],
  );

  return { supported, speakingId, speak, stop, missingUrduVoice };
}
