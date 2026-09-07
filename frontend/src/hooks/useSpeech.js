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
  const [error, setError] = useState(null);
  const utteranceRef = useRef(null);
  const keepAliveRef = useRef(null);
  const silenceRef = useRef(null);
  const startedRef = useRef(false);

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
    window.clearInterval(keepAliveRef.current);
    window.clearTimeout(silenceRef.current);
    setSpeakingId(null);
  }, []);

  // Written and spoken are different languages: toSpeech turns headings, LaTeX, symbols
  // and citation lines into words a teacher would actually say.
  const speakableText = useCallback((raw) => toSpeech(raw), []);

  // Chrome will not speak one long utterance: it cuts out after roughly fifteen seconds,
  // and calling cancel() immediately before speak() often leaves it silent altogether.
  // Both are worked around by speaking the answer as a queue of short pieces, with a
  // keep-alive nudge while it runs.
  const chunk = useCallback((content) => {
    const sentences = content.match(/[^.!?۔]+[.!?۔]*\s*/g) || [content];
    const pieces = [];
    let current = "";
    sentences.forEach((sentence) => {
      if ((current + sentence).length > 180 && current) {
        pieces.push(current.trim());
        current = sentence;
      } else {
        current += sentence;
      }
    });
    if (current.trim()) {
      pieces.push(current.trim());
    }
    return pieces;
  }, []);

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

      const content = speakableText(text);
      if (!content) {
        return;
      }
      const pieces = chunk(content);
      const voice = pickVoice(text);

      synth.cancel();
      setError(null);
      setSpeakingId(id);

      // Chrome pauses itself on long reads; this nudge keeps it going.
      window.clearInterval(keepAliveRef.current);
      keepAliveRef.current = window.setInterval(() => {
        if (window.speechSynthesis.speaking) {
          window.speechSynthesis.pause();
          window.speechSynthesis.resume();
        }
      }, 9000);

      const finish = () => {
        window.clearInterval(keepAliveRef.current);
        window.clearTimeout(silenceRef.current);
        setSpeakingId(null);
      };

      const say = (index) => {
        if (index >= pieces.length) {
          finish();
          return;
        }
        const utterance = new SpeechSynthesisUtterance(pieces[index]);
        if (index === 0) {
          // Chrome on Linux often accepts speak() and then plays nothing at all. Without
          // this the button just goes quiet and the student thinks the app is broken.
          startedRef.current = false;
          window.clearTimeout(silenceRef.current);
          silenceRef.current = window.setTimeout(() => {
            if (!startedRef.current) {
              setError("silent");
              finish();
            }
          }, 2000);
          utterance.onstart = () => {
            startedRef.current = true;
            window.clearTimeout(silenceRef.current);
          };
        }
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
        utterance.onend = () => say(index + 1);
        utterance.onerror = (event) => {
          // "interrupted" is what stopping looks like, and is not a failure.
          if (event?.error && event.error !== "interrupted" && event.error !== "canceled") {
            setError(event.error);
          }
          finish();
        };
        utteranceRef.current = utterance;
        window.speechSynthesis.speak(utterance);
      };

      // A tick after cancel(): speaking in the same breath is what leaves Chrome silent.
      window.setTimeout(() => say(0), 60);
    },
    [chunk, pickVoice, speakableText, speakingId, stop],
  );

  return { supported, speakingId, speak, stop, missingUrduVoice, error };
}
