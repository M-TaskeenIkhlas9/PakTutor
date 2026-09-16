/**
 * What it does: Offers the follow-ups a stuck student would not think to type.
 * Parameters: answer (string) - the answer just given; onAsk (function) - sends a follow-up;
 *   notebook (object) - session and book, so she can keep the answer in her own words.
 * Returns: JSX row of chips, or nothing when the answer does not call for any.
 *
 * Someone who finds a subject hard cannot usually name what confused her. "I still don't get
 * it" is the whole of what she can say, and she will not type even that if she has to invent
 * the wording. So the wording is already here, and the chips change with what the answer was.
 */
import { AddToNotebook } from "./AddToNotebook.jsx";

const SIMPLER = { label: "I still don't get it", ask: "I still don't understand. Explain that again in a simpler way, with easier numbers, and go slower." };
const IN_URDU = { label: "Roman Urdu mein", ask: "Yehi cheez Roman Urdu mein samjhao, maths ke symbols English mein hi rakhna." };
const PRACTICE = { label: "Give me one to try", ask: "Give me one more question just like this to practise, with different numbers. Do not solve it — just give me the answer at the end so I can check." };
const WHY = { label: "Why that step?", ask: "Explain why that step works. Which rule is it, and why does it apply here?" };
const WHERE = { label: "Where is this in my book?", ask: "Which page and unit of my textbook is this from?" };
const NEXT = { label: "Next question", ask: "Now do the next question in the same exercise, the same way." };

// A worked solution has steps to question and a method to practise; an explanation does not.
const hasWorking = (text) =>
  /\$|\\frac|\\sqrt|=\s*[-\d]|\bstep\b/i.test(text || "");

const looksLikeAList = (text) =>
  ((text || "").match(/^\s*\d{1,2}[.)]\s/gm) || []).length >= 3;

export function NextSteps({ answer, onAsk, notebook }) {
  const text = answer || "";
  if (text.length < 120) {
    return null;
  }

  const chips = [SIMPLER];
  if (hasWorking(text)) {
    chips.push(WHY, PRACTICE);
  }
  if (looksLikeAList(text)) {
    chips.push(NEXT);
  }
  chips.push(IN_URDU, WHERE);

  return (
    <div className="mt-5 flex flex-wrap items-start gap-1.5">
      {chips.slice(0, 5).map((chip) => (
        <button
          key={chip.label}
          type="button"
          onClick={() => onAsk?.(chip.ask)}
          className="rounded-full border border-line bg-paper-card px-3 py-1.5 text-[12px] font-medium text-ink-mute transition hover:border-board-line hover:bg-board-tint hover:text-board"
        >
          {chip.label}
        </button>
      ))}
      {notebook?.sessionId && (
        <AddToNotebook
          sessionId={notebook.sessionId}
          subject={notebook.subject}
          grade={notebook.grade}
          kind="note"
          fix={text.slice(0, 6000)}
          source="chat"
          label="Keep this in my notebook"
          compact
        />
      )}
    </div>
  );
}
