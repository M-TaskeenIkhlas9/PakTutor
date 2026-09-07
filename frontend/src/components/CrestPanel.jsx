/**
 * What it does: The panel beside the welcome: a line of Urdu calligraphy over a drawn
 *   skyline of Faisal Mosque and Minar-e-Pakistan. It says whose exam this is without
 *   a paragraph of copy.
 * Parameters: none.
 * Returns: JSX illustrated panel.
 */
export function CrestPanel() {
  return (
    <div className="relative hidden min-h-[340px] overflow-hidden rounded-2xl bg-gradient-to-b from-board-tint to-paper-card lg:block">
      <div className="relative z-10 px-7 pt-9 text-right">
        <p className="font-urdu text-[1.6rem] leading-[2.4] text-board-deep" lang="ur" dir="rtl">
          تعلیم سے روشن مستقبل
        </p>
        <p className="mt-1 font-sans text-sm font-medium text-ink-mute">
          A brighter Pakistan through education
        </p>
      </div>

      <svg
        viewBox="0 0 420 200"
        className="absolute inset-x-0 bottom-0 w-full text-board"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.42"
        aria-hidden="true"
      >
        {/* Minar-e-Pakistan: a tapering tower on a stepped platform. */}
        <path d="M96 190V92l4-30 4 30v98" />
        <path d="M96 92h8M94 112h12M94 136h12M94 160h12" />
        <path d="M100 62V50" />
        <path d="M80 190v-8h40v8M72 190h56" />

        {/* Faisal Mosque: the folded tent roof, its base, and four minarets. */}
        <path d="M206 178l44-70 44 70z" />
        <path d="M250 108v70M228 143l22-35 22 35" />
        <path d="M198 190v-12h104v12" />
        <path d="M186 190V96l3-12 3 12v94" />
        <path d="M189 84V74" />
        <path d="M308 190V96l3-12 3 12v94" />
        <path d="M311 84V74" />
        <path d="M170 190h160" />

        {/* A quiet skyline so the landmarks sit in a place, not on a blank field. */}
        <path d="M0 190h150M330 190h90" opacity="0.6" />
        <path d="M24 190v-26h20v26M50 190v-16h14v16M352 190v-32h18v32M376 190v-20h16v20" opacity="0.45" />
      </svg>
    </div>
  );
}
