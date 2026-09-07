/** @type {import('tailwindcss').Config} */

// Every colour is a CSS variable holding RGB channels, so the whole app switches theme by
// swapping variables rather than by scattering dark: variants through every component.
const token = (name) => ({ opacityValue }) =>
  opacityValue === undefined ? `rgb(var(${name}))` : `rgb(var(${name}) / ${opacityValue})`;

export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: token("--c-paper"),
          deep: token("--c-paper-deep"),
          card: token("--c-paper-card"),
        },
        ink: {
          DEFAULT: token("--c-ink"),
          soft: token("--c-ink-soft"),
          mute: token("--c-ink-mute"),
        },
        board: {
          DEFAULT: token("--c-board"),
          deep: token("--c-board-deep"),
          tint: token("--c-board-tint"),
          line: token("--c-board-line"),
        },
        rail: token("--c-rail"),
        marker: { DEFAULT: token("--c-marker"), tint: token("--c-marker-tint") },
        pen: { DEFAULT: token("--c-pen"), tint: token("--c-pen-tint") },
        line: { DEFAULT: token("--c-line"), soft: token("--c-line-soft") },
        physics: { DEFAULT: token("--c-physics"), tint: token("--c-physics-tint") },
        chemistry: { DEFAULT: token("--c-chemistry"), tint: token("--c-chemistry-tint") },
        biology: { DEFAULT: token("--c-biology"), tint: token("--c-biology-tint") },
        mathematics: { DEFAULT: token("--c-mathematics"), tint: token("--c-mathematics-tint") },
      },
      fontFamily: {
        sans: ['"Schibsted Grotesk"', "system-ui", "-apple-system", "sans-serif"],
        read: ['"Newsreader"', "Georgia", "serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
        urdu: ['"Noto Nastaliq Urdu"', "serif"],
      },
      maxWidth: { measure: "68ch" },
      borderRadius: { xl: "0.875rem", "2xl": "1.125rem", "3xl": "1.5rem" },
      boxShadow: {
        page: "0 1px 2px rgb(var(--c-shadow) / 0.06), 0 10px 30px -24px rgb(var(--c-shadow) / 0.5)",
        lift: "0 2px 8px rgb(var(--c-shadow) / 0.08), 0 24px 48px -28px rgb(var(--c-shadow) / 0.55)",
      },
      keyframes: {
        rise: { "0%": { opacity: "0", transform: "translateY(8px)" }, "100%": { opacity: "1", transform: "none" } },
        blink: { "0%, 80%, 100%": { opacity: "0.22" }, "40%": { opacity: "1" } },
      },
      animation: { rise: "rise 260ms cubic-bezier(0.2,0.7,0.3,1) both", blink: "blink 1.2s infinite" },
    },
  },
  plugins: [],
};
