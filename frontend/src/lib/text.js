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
