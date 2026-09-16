import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import "katex/dist/katex.min.css";
import { DiagramBlock } from "./DiagramBlock.jsx";
import { GraphBlock } from "./GraphBlock.jsx";
import { PageFigures } from "./PageFigures.jsx";
import { normalizeMath, scriptProps } from "../lib/text.js";
import { NextSteps } from "./NextSteps.jsx";

/**
 * What it does: Renders one turn of the conversation, with its textbook pages in the margin.
 * Parameters: id (string), role ('user'|'assistant'), content (string), sources (array),
 *   onSpeak (function), speaking (boolean), canSpeak (boolean),
 *   noVoiceFor (function) - whether this device can actually say this text.
 * Returns: JSX message block.
 *
 * A textbook keeps its figures and references in the margin beside the text, so on a wide
 * screen the pages, page numbers and the listen control sit there too, and the prose keeps a
 * reading measure instead of stretching across the window.
 */

/**
 * What it does: Turns a fenced block into a drawing when the tutor asked for one.
 * Parameters: className (string) - the fence language, children (node) - the block body.
 * Returns: JSX diagram, graph, or ordinary code.
 */
function CodeBlock({ className = "", children }) {
  const language = /language-(\w+)/.exec(className || "")?.[1];
  const body = String(children || "").replace(/\n$/, "");

  if (language === "mermaid") {
    return <DiagramBlock code={body} />;
  }

  if (language === "graph" || language === "plot") {
    try {
      return <GraphBlock spec={JSON.parse(body)} />;
    } catch {
      // A malformed spec should read as text, not break the answer.
      return <pre>{body}</pre>;
    }
  }

  return <pre>{body}</pre>;
}

const markdown = {
  p: ({ children }) => <p>{children}</p>,
  pre: ({ children }) => <>{children}</>,
  code: ({ inline, className, children }) =>
    inline ? <code className={className}>{children}</code> : (
      <CodeBlock className={className}>{children}</CodeBlock>
    ),
  h1: ({ children }) => <h3>{children}</h3>,
  h2: ({ children }) => <h3>{children}</h3>,
  h3: ({ children }) => <h4>{children}</h4>,
  h4: ({ children }) => <h4>{children}</h4>,
  hr: () => <hr className="my-7 border-line" />,
  a: ({ href, children }) => (
    <a href={href} className="text-board underline decoration-board-line underline-offset-2">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table>{children}</table>
    </div>
  ),
};

export function MessageBubble({
  id,
  role,
  content,
  sources,
  onSpeak,
  speaking,
  canSpeak,
  noVoiceFor,
  onAsk,
  notebook,
}) {
  const text = normalizeMath(content ?? "");
  const script = scriptProps(text);

  if (role === "user") {
    return (
      <div className="animate-rise mb-8 flex justify-start">
        <div className="max-w-measure">
          <p className="eyebrow mb-1.5">You asked</p>
          <p
            className={`font-sans text-[1.06rem] font-medium leading-snug text-ink ${script.className || ""}`}
            lang={script.lang}
            dir={script.dir}
          >
            {text}
          </p>
        </div>
      </div>
    );
  }

  const pages = Array.from(
    new Map(
      ((sources || []).some((s) => s?.cited) ? sources.filter((s) => s?.cited) : sources || [])
        .filter((s) => s?.page)
        .map((s) => [`${s.source_file}-${s.page}`, s]),
    ).values(),
  ).slice(0, 6);

  return (
    <article className="animate-rise mb-12 grid gap-6 xl:grid-cols-[minmax(0,1fr)_216px] xl:gap-10">
      <div className="min-w-0 border-l-2 border-pen/30 pl-5">
        <div
          className={`prose-study ${script.className || ""}`}
          lang={script.lang}
          dir={script.dir}
        >
          <ReactMarkdown
            remarkPlugins={[remarkGfm, remarkBreaks, remarkMath]}
            rehypePlugins={[
              // One malformed formula must never take the whole answer down with it.
              [rehypeKatex, { throwOnError: false, strict: false, errorColor: "#B3402F" }],
            ]}
            components={markdown}
          >
            {text}
          </ReactMarkdown>
        </div>

        {onAsk && <NextSteps answer={text} onAsk={onAsk} notebook={notebook} />}

        {canSpeak && (
          <button
            type="button"
            onClick={() => onSpeak?.(id, text)}
            aria-pressed={speaking}
            className={`mt-5 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-mono text-[11px] uppercase tracking-[0.12em] transition xl:hidden ${
              speaking ? "bg-board text-white" : "bg-board-tint text-board hover:bg-board-line/60"
            }`}
          >
            {speaking ? "Stop" : "Listen"}
          </button>
        )}
      </div>

      {/* The margin: on a wide screen it holds what a textbook keeps beside the text. */}
      <aside className="min-w-0 self-start xl:sticky xl:top-6 xl:pt-1">
        {canSpeak && (
          <button
            type="button"
            onClick={() => onSpeak?.(id, text)}
            aria-pressed={speaking}
            className={`mb-4 hidden w-full items-center justify-center gap-1.5 rounded-lg border px-2.5 py-2 font-mono text-[11px] uppercase tracking-[0.12em] transition xl:inline-flex ${
              speaking
                ? "border-board bg-board text-white"
                : "border-line bg-paper-card text-board hover:border-board-line hover:bg-board-tint"
            }`}
          >
            {speaking ? (
              <>
                <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <rect x="6" y="5" width="4" height="14" rx="1" />
                  <rect x="14" y="5" width="4" height="14" rx="1" />
                </svg>
                Stop
              </>
            ) : (
              <>
                <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <path d="M11 5 6 9H3v6h3l5 4V5z" />
                </svg>
                Listen
              </>
            )}
          </button>
        )}

        {pages.length > 0 && (
          <>
            <p className="eyebrow mb-2">In your book</p>
            <div className="mb-3 flex flex-wrap gap-1.5" dir="ltr">
              {pages.map((s, index) => (
                <span key={index} className="tag" title={s.source_file || ""}>
                  p.{s.page}
                  {s.chapter ? <span className="text-board/55">·u{s.chapter}</span> : null}
                </span>
              ))}
            </div>
          </>
        )}

        {canSpeak && noVoiceFor?.(text) && (
          <p className="mt-2 font-sans text-[13px] text-ink-mute">
            This device has no Urdu voice, so reading aloud would not sound like Urdu. Install
            an Urdu or Hindi voice in your phone's language settings, or ask in Roman Urdu.
          </p>
        )}

        <PageFigures sources={sources || []} />
      </aside>
    </article>
  );
}
