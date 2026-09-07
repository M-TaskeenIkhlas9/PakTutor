import { useEffect, useRef, useState } from "react";
import { useTheme } from "../hooks/useTheme.js";

/**
 * What it does: Draws a diagram the tutor described in Mermaid, for processes and structures.
 * Parameters: code (string) - the Mermaid source, caption (string|undefined).
 * Returns: JSX diagram, or the source text when it cannot be drawn.
 *
 * Mermaid is loaded only when an answer actually contains a diagram, so a student who only
 * asks text questions never downloads it.
 */
let mermaidPromise = null;

// The diagram's own palette, matched to whichever theme the student is reading in.
const PALETTES = {
  light: {
    background: "#FAF8F3",
    primaryColor: "#E9F1ED",
    primaryTextColor: "#141A17",
    primaryBorderColor: "#0A5540",
    lineColor: "#7C8783",
    secondaryColor: "#FDF3D6",
    tertiaryColor: "#FFFFFF",
  },
  dark: {
    background: "#121714",
    primaryColor: "#17251F",
    primaryTextColor: "#E8EDE9",
    primaryBorderColor: "#57B894",
    lineColor: "#86918B",
    secondaryColor: "#2A2415",
    tertiaryColor: "#191F1B",
  },
};

function loadMermaid() {
  if (!mermaidPromise) {
    mermaidPromise = import("mermaid").then(({ default: mermaid }) => mermaid);
  }
  return mermaidPromise;
}

/**
 * What it does: Points Mermaid at the palette for the theme now showing.
 * Parameters: mermaid (object), theme (string).
 * Returns: None.
 */
function configure(mermaid, theme) {
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    fontFamily: '"Schibsted Grotesk", system-ui, sans-serif',
    theme: "base",
    // Natural size keeps labels legible; the figure scrolls sideways when a chain is long.
    flowchart: { useMaxWidth: false, htmlLabels: true, nodeSpacing: 34, rankSpacing: 44, padding: 10 },
    themeVariables: { ...(PALETTES[theme] || PALETTES.light), fontSize: "15px" },
  });
}

/**
 * What it does: Makes a model's diagram source safe for the renderer.
 * Parameters: source (string) - raw Mermaid text.
 * Returns: string - the same diagram with node labels quoted.
 *
 * Mermaid fails on brackets, commas and colons inside an unquoted label, and models write
 * labels like [ATP formed (photophosphorylation)] constantly. Quoting them fixes the parse
 * without changing what the diagram says.
 */
function sanitizeMermaid(source) {
  return String(source || "")
    .replace(/\[([^\]\n]+)\]/g, (whole, label) => {
      const text = label.trim();
      if (/^["'`]/.test(text) || !/[(),:;]/.test(text)) {
        return whole;
      }
      return `["${text.replace(/"/g, "'")}"]`;
    })
    .replace(/\(\(([^)\n]+)\)\)/g, (whole, label) =>
      /[(),:;]/.test(label) ? `(("${label.trim().replace(/"/g, "'")}"))` : whole,
    );
}

export function DiagramBlock({ code, caption }) {
  const { resolved } = useTheme();
  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  const idRef = useRef(`d${Math.random().toString(36).slice(2, 9)}`);

  useEffect(() => {
    let cancelled = false;
    const draw = async () => {
      try {
        const mermaid = await loadMermaid();
        configure(mermaid, resolved);
        const { svg: out } = await mermaid.render(
          `${idRef.current}-${resolved}`,
          sanitizeMermaid(code).trim(),
        );
        if (!cancelled) {
          setSvg(out);
        }
      } catch {
        if (!cancelled) {
          setFailed(true);
        }
      }
    };
    draw();
    return () => {
      cancelled = true;
    };
  }, [code, resolved]);

  if (failed) {
    // A diagram that will not draw must not hide what it was trying to say.
    return (
      <figure className="my-5 rounded-xl border border-line bg-paper-deep p-4">
        <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[0.78rem] text-ink-soft">{code}</pre>
        <figcaption className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-mute">
          Diagram source
        </figcaption>
      </figure>
    );
  }

  return (
    <figure className="my-5 overflow-x-auto rounded-xl border border-line bg-paper-card p-4">
      {svg ? (
        <div className="flex min-w-min justify-center [&_svg]:h-auto" dangerouslySetInnerHTML={{ __html: svg }} />
      ) : (
        <p className="py-6 text-center font-mono text-[11px] uppercase tracking-[0.14em] text-ink-mute">
          Drawing diagram…
        </p>
      )}
      {caption && (
        <figcaption className="mt-3 text-center font-read text-sm text-ink-mute">{caption}</figcaption>
      )}
    </figure>
  );
}
