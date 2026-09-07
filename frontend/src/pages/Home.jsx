import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Navbar } from "../components/Navbar.jsx";
import { CrestPanel } from "../components/CrestPanel.jsx";
import { SubjectCard } from "../components/SubjectCard.jsx";
import { useSession } from "../hooks/sessionContext.jsx";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

/**
 * What it does: The front door. Pick your class, open a book, and see that the app really
 *   holds your textbook.
 * Parameters: none.
 * Returns: JSX landing page.
 */
const SUBJECTS = [
  { slug: "physics", label: "Physics", urdu: "فزکس" },
  { slug: "chemistry", label: "Chemistry", urdu: "کیمسٹری" },
  { slug: "biology", label: "Biology", urdu: "حیاتیات" },
  { slug: "mathematics", label: "Mathematics", urdu: "ریاضی" },
];

// Real pages from the indexed books: the proof that this is their own textbook.
const SPREAD = [
  { file: "physics_9.pdf", page: 34, caption: "Physics 9 · p.34" },
  { file: "chemistry_9.pdf", page: 13, caption: "Chemistry 9 · p.13" },
  { file: "biology_10.pdf", page: 30, caption: "Biology 10 · p.30" },
];

export function Home() {
  const navigate = useNavigate();
  const { grade, setGrade, setSubject } = useSession();
  const [pagesFailed, setPagesFailed] = useState(false);

  const openBook = (slug) => {
    setSubject(slug);
    navigate("/chat");
  };

  return (
    <div className="min-h-screen bg-paper">
      <Navbar />

      <main className="mx-auto max-w-6xl px-5 pb-16 pt-8 sm:px-8 sm:pt-12">
        <section className="overflow-hidden rounded-3xl border border-line bg-paper-card shadow-page">
          <div className="grid items-center gap-8 p-6 sm:p-10 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,0.55fr)]">
            <div>
              <p className="eyebrow">Federal Board Matric · SSC-I &amp; SSC-II</p>
              <h1 className="mt-3 font-sans text-[2.4rem] font-bold leading-[1.05] tracking-[-0.03em] text-ink sm:text-[3rem]">
                Learn. Practice. <span className="text-board">Excel.</span>
              </h1>
              <p className="mt-4 max-w-lg font-sans text-base leading-[1.6] text-ink-soft">
                Your study companion for the <strong className="font-semibold text-ink">National Book
                Foundation</strong> textbooks. Ask questions, sit real board papers, take chapter
                tests, and see your progress — in one place.
              </p>
              <p className="mt-3 font-urdu text-lg text-ink-mute" lang="ur" dir="rtl">
                اپنی نصابی کتاب سے سوال پوچھیں، اردو یا انگریزی میں۔
              </p>

              <div className="mt-8 grid gap-4 md:grid-cols-[200px_minmax(0,1fr)]">
                <div className="rounded-2xl border border-line bg-paper p-5">
                  <p className="eyebrow mb-2.5">Select your class</p>
                  <div className="flex gap-2">
                    {[
                      { value: 9, label: "SSC-I", sub: "Class 9" },
                      { value: 10, label: "SSC-II", sub: "Class 10" },
                    ].map((option) => (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => setGrade(option.value)}
                        aria-pressed={grade === option.value}
                        className={`whitespace-nowrap rounded-xl border px-3.5 py-2.5 text-left transition ${
                          grade === option.value
                            ? "border-board bg-board text-white"
                            : "border-line bg-paper-card text-ink hover:border-board-line"
                        }`}
                      >
                        <span className="block font-sans text-[15px] font-bold leading-tight">{option.label}</span>
                        <span
                          className={`block font-mono text-[10px] uppercase tracking-[0.1em] ${
                            grade === option.value ? "text-white/75" : "text-ink-mute"
                          }`}
                        >
                          {option.sub}
                        </span>
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    onClick={() => openBook(SUBJECTS[0].slug)}
                    className="btn-primary mt-4 w-full"
                  >
                    Get started
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M5 12h13M13 6l6 6-6 6" />
                    </svg>
                  </button>
                </div>

                <div className="rounded-2xl border border-line bg-paper p-5">
                  <p className="eyebrow mb-2.5">Select a subject</p>
                  <div className="grid gap-2 sm:grid-cols-[repeat(2,minmax(0,1fr))]">
                    {SUBJECTS.map((subject) => (
                      <SubjectCard key={subject.slug} subject={subject} onSelect={openBook} />
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <CrestPanel />
          </div>

          <ul className="grid gap-px border-t border-line bg-line sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["Real textbooks", "National Book Foundation, 2022-23", "book"],
              ["1,733 real questions", "362 from FBISE model papers", "check"],
              ["Chapter tests and full papers", "In the board's own structure", "paper"],
              ["Answers with page numbers", "Opened from your own book", "page"],
              ["English and Urdu", "Ask in either language", "globe"],
            ].map(([title, note, mark]) => (
              <li key={title} className="flex items-start gap-3 bg-paper-card px-5 py-4">
                <span className="mt-0.5 shrink-0 text-board">
                  <FeatureMark mark={mark} />
                </span>
                <span className="min-w-0">
                  <span className="block font-sans text-[14px] font-semibold leading-snug text-ink">{title}</span>
                  <span className="mt-0.5 block font-sans text-[12.5px] leading-snug text-ink-mute">{note}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      </main>
    </div>
  );
}

/**
 * What it does: A small mark beside each of the things the app does.
 * Parameters: mark (string) - which mark to draw.
 * Returns: JSX icon.
 */
function FeatureMark({ mark }) {
  const paths = {
    book: "M4 5.5c2.5-.6 5-.3 7 1v12c-2-1.3-4.5-1.6-7-1zM20 5.5c-2.5-.6-5-.3-7 1v12c2-1.3 4.5-1.6 7-1z",
    check: "M20 6.5 9.5 17 4 11.5",
    paper: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h6M9 16h4",
    page: "M5 4h11l3 3v13H5zM9 9h7M9 13h7M9 17h4",
    globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.6 2.5 15.4 0 18M12 3c-2.5 2.6-2.5 15.4 0 18",
  };
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={paths[mark] || paths.check} />
    </svg>
  );
}
