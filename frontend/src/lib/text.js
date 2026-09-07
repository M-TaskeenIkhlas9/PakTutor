/**
 * What it does: Detects Urdu or Arabic script so the app can switch to the Nastaliq face.
 * Parameters: value (string) - any message text.
 * Returns: boolean - true when the text is mostly Arabic-script characters.
 */
export function isUrdu(value) {
  const text = String(value || "");
  if (!text.trim()) {
    return false;
  }
  const arabic = (text.match(/[؀-ۿݐ-ݿ]/g) || []).length;
  const letters = (text.match(/\p{L}/gu) || []).length || 1;
  return arabic / letters > 0.3;
}

/**
 * What it does: Picks the font class, language and direction for a block of text.
 * Parameters: value (string).
 * Returns: object of props to spread onto the element that renders the text.
 */
export function scriptProps(value) {
  return isUrdu(value)
    ? { className: "font-urdu", lang: "ur", dir: "rtl" }
    : { dir: "auto" };
}

/**
 * What it does: Makes one display formula safe to render.
 * Parameters: body (string) - the contents between the maths delimiters.
 * Returns: string - the same maths, dedented, and wrapped in an alignment environment when
 *   it needs one.
 *
 * Two habits break these blocks. Models write multi-line working with & and \\ but forget
 * \begin{aligned}, which is a hard parse error. They also indent continuation lines, and four
 * leading spaces turn the rest of the answer into a code block.
 */
function repairMath(body) {
  const text = String(body || "")
    .split("\n")
    .map((line) => line.replace(/^\s+/, ""))
    .join("\n")
    .trim();

  if (!text) {
    return text;
  }
  const hasEnvironment = /\\begin\{[a-z*]+\}/i.test(text);
  const usesAlignment = text.includes("&") || /\\\\/.test(text);
  if (hasEnvironment || !usesAlignment) {
    return text;
  }
  return `\\begin{aligned}${text}\\end{aligned}`;
}

/**
 * What it does: Stops stray indentation from being read as a code block.
 * Parameters: value (string) - answer text, with fenced blocks already protected.
 * Returns: string - the same text with deep leading indentation trimmed back.
 *
 * Tutor answers never contain indented code, so any four-space indent is an accident of the
 * model's formatting, and markdown would otherwise render that prose as a black code block.
 */
function softenIndentation(value) {
  let inFence = false;
  return String(value || "")
    .split("\n")
    .map((line) => {
      if (/^\s*```/.test(line)) {
        inFence = !inFence;
        return line;
      }
      if (inFence) {
        return line;
      }
      return line.replace(/^ {4,}(?=\S)/, "  ");
    })
    .join("\n");
}

/**
 * What it does: Rewrites the maths a model emits into what the renderer can read.
 * Parameters: value (string) - raw answer text.
 * Returns: string - display maths in $$, inline maths in $, alignment and indentation repaired.
 *
 * Models switch between \[ ... \], \( ... \) and $$ ... $$, and only the dollar form is
 * parsed, so without this the student sees raw LaTeX source instead of a formula.
 */
export function normalizeMath(value) {
  // The body always starts on its own line: anything sharing the line with the opening $$
  // is read as a fence label and thrown away, which silently ate \begin{aligned}.
  const block = (body) => `\n\n$$\n${repairMath(body)}\n$$\n\n`;

  const text = String(value || "")
    .replace(/\\\[([\s\S]*?)\\\]/g, (_, body) => block(body))
    .replace(/\\\(([\s\S]*?)\\\)/g, (_, body) => `$${String(body).replace(/\s+/g, " ").trim()}$`)
    .replace(/\$\$([\s\S]*?)\$\$/g, (_, body) => block(body));

  return softenIndentation(text);
}

// Spoken and written are not the same language. An answer on screen carries headings,
// bullet marks, LaTeX, page citations and symbols — all of which a speech engine reads
// out literally, so "F = ma" becomes "F  m a" and the student hears the citation line
// read aloud at the end. This turns the written answer into something a teacher would
// actually say.

const SYMBOL_WORDS = [
  [/\s*=\s*/g, " equals "],
  [/\s*≈\s*/g, " is about "],
  [/\s*≠\s*/g, " is not equal to "],
  [/\s*≥\s*/g, " is greater than or equal to "],
  [/\s*≤\s*/g, " is less than or equal to "],
  [/\s*>\s*/g, " is greater than "],
  [/\s*<\s*/g, " is less than "],
  [/\s*±\s*/g, " plus or minus "],
  [/\s*[×✕]\s*/g, " times "],
  [/\s*÷\s*/g, " divided by "],
  [/\s*→\s*/g, " gives "],
  [/\s*\+\s*/g, " plus "],
  [/(\d)\s*[-−]\s*(\d)/g, "$1 minus $2"],
  [/(\w)\s*\/\s*(\w)/g, "$1 per $2"],
];

// Units are written short and said long.
const UNIT_WORDS = [
  [/\bm\/s2\b|\bm s-2\b|\bms-2\b/gi, "metres per second squared"],
  [/\bm\/s\b|\bms-1\b/gi, "metres per second"],
  [/\bkm\/h\b/gi, "kilometres per hour"],
  [/\bcm3\b/gi, "cubic centimetres"],
  [/\bkg\b/g, "kilograms"],
  [/\bcm\b/g, "centimetres"],
  [/\bmm\b/g, "millimetres"],
  [/\bN\b(?![a-z])/g, "newtons"],
  [/\bJ\b(?![a-z])/g, "joules"],
  [/\bW\b(?![a-z])/g, "watts"],
  [/\bPa\b/g, "pascals"],
  [/\bHz\b/g, "hertz"],
  [/°C/g, " degrees celsius"],
  [/\bΔ/g, "change in "],
];

// Urdu typed in English letters. The speech engine cannot tell it from English, but the
// two need different voices: an Indian English voice says "qanoon" and "jism" far closer
// to right than an American one, and a Hindi voice usually cannot read Latin script at all.
const ROMAN_URDU_WORDS = [
  "hai", "hain", "hota", "hoti", "karta", "karti", "kya", "kia", "kaise", "kese",
  "kyun", "jab", "phir", "lekin", "aur", "ka", "ke", "ki", "ko", "se", "mein", "par",
  "yeh", "wo", "iska", "uska", "samjhao", "batao", "qanoon", "jism", "raftaar",
  "doosra", "pehla", "teesra", "matlab", "misal", "wajah",
];

/**
 * What it does: Says whether a line is Urdu written in English letters.
 * Parameters: value (string) - the text to judge.
 * Returns: boolean - true when enough Roman Urdu words are present.
 */
export function isRomanUrdu(value) {
  const words = String(value || "").toLowerCase().match(/[a-z]+/g) || [];
  if (words.length < 3) {
    return false;
  }
  const hits = words.filter((word) => ROMAN_URDU_WORDS.includes(word)).length;
  return hits >= 3 || hits / words.length > 0.12;
}

/**
 * What it does: Rewrites a written answer as something to be said aloud.
 * Parameters: raw (string) - the answer as it appears on screen.
 * Returns: string - the same explanation, spoken.
 */
export function toSpeech(raw) {
  let text = String(raw || "");

  // The citation line is for the eye, not the ear.
  text = text.replace(/\n*\s*\*{0,2}Sources?\s+used\s*:?[\s\S]*$/i, "");
  // So is a page reference dropped mid-sentence.
  text = text.replace(/\((?:see\s+)?pages?\s*[\d,\s–-]+\)/gi, "");
  // Code and diagram blocks are not read.
  text = text.replace(/```[\s\S]*?```/g, " ");

  // Maths: keep what is inside the delimiters, drop the delimiters and the commands.
  text = text
    .replace(/\$\$([\s\S]*?)\$\$/g, " $1. ")
    .replace(/\$([^$]*)\$/g, " $1 ")
    .replace(/\\begin\{[^}]*\}|\\end\{[^}]*\}/g, " ")
    .replace(/\\frac\s*\{([^}]*)\}\s*\{([^}]*)\}/g, " $1 over $2 ")
    .replace(/\\sqrt\s*\{([^}]*)\}/g, " square root of $1 ")
    .replace(/\^\s*\{?2\}?/g, " squared")
    .replace(/\^\s*\{?3\}?/g, " cubed")
    .replace(/_\s*\{?([a-z0-9]+)\}?/gi, " $1")
    .replace(/\\[a-zA-Z]+/g, " ")
    .replace(/[{}\\]/g, " ");

  // A heading is a signpost on the page; spoken, it becomes a short sentence that ends.
  text = text.replace(/^\s*#{1,6}\s*(.+)$/gm, "$1.");
  // A bullet becomes a pause, not a spoken dash.
  text = text.replace(/^\s*[-*•]\s+/gm, "");
  text = text.replace(/^\s*(\d+)[.)]\s+/gm, "$1. ");
  // Only a ">" at the start of a line is a quote mark; anywhere else it is "greater than".
  text = text.replace(/^\s*>\s?/gm, "");
  text = text.replace(/[*_`|]/g, " ");

  UNIT_WORDS.forEach(([pattern, word]) => {
    text = text.replace(pattern, word);
  });
  SYMBOL_WORDS.forEach(([pattern, word]) => {
    text = text.replace(pattern, word);
  });

  return text
    .replace(/\s*\n\s*\n\s*/g, ". ")
    .replace(/\s*\n\s*/g, ", ")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,])/g, "$1")
    // Urdu ends a sentence with "۔"; adding a full stop after it makes the voice pause twice.
    .replace(/۔\s*\./g, "۔")
    .replace(/([.,])\1+/g, "$1")
    .replace(/\.\s*,/g, ".")
    .trim();
}
