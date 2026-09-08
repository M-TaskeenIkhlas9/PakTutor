# 🎓 PakTutor AI — Bilingual AI Tutor for Pakistani Students
> RAG-powered tutoring system trained on FSc/Matric curriculum with Urdu/English voice support

---

## 📌 Project Overview

PakTutor AI is a full-stack bilingual AI tutoring application that helps Pakistani FSc and Matric students study more effectively. Students can ask questions in Urdu or English (by text or voice), get answers directly from their textbooks, generate practice MCQs, and track their weak topics — all for free.

**Target Users:** FSc Part 1 & 2, Matric students in Pakistan  
**Languages Supported:** English and Urdu  
**Subjects Covered:** Physics, Chemistry, Biology, Mathematics

---

## 🏗️ Full Project Structure

Build this exact folder structure:

```
paktutor-ai/
├── backend/
│   ├── main.py                  # FastAPI app entry point
│   ├── requirements.txt         # All Python dependencies
│   ├── .env                     # API keys (never commit this)
│   │
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── pdf_loader.py        # Load and chunk textbook PDFs
│   │   ├── embedder.py          # Embed chunks into ChromaDB
│   │   └── preprocessor.py     # Clean and prepare text
│   │
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── retriever.py         # Query ChromaDB for relevant chunks
│   │   ├── generator.py         # Send context + question to LLM
│   │   └── chain.py             # Full RAG chain using LangChain
│   │
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── quiz_agent.py        # Generate MCQs on any topic
│   │   ├── evaluator_agent.py   # Check answers and explain mistakes
│   │   └── topic_tracker.py    # Track weak topics per session
│   │
│   ├── voice/
│   │   ├── __init__.py
│   │   └── transcriber.py       # Whisper API for voice-to-text
│   │
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── chat.py              # POST /chat endpoint
│   │   ├── quiz.py              # POST /quiz/generate endpoint
│   │   ├── voice.py             # POST /voice/transcribe endpoint
│   │   └── tracker.py           # GET /tracker/weak-topics endpoint
│   │
│   └── data/
│       ├── textbooks/           # Place PDF textbooks here
│       │   ├── physics_fsc1.pdf
│       │   ├── chemistry_fsc1.pdf
│       │   ├── biology_fsc1.pdf
│       │   └── math_fsc1.pdf
│       └── chroma_db/           # Auto-generated vector store
│
├── frontend/
│   ├── package.json
│   ├── public/
│   └── src/
│       ├── App.jsx              # Main app component
│       ├── main.jsx             # React entry point
│       │
│       ├── components/
│       │   ├── ChatWindow.jsx   # Main chat interface
│       │   ├── MessageBubble.jsx # Individual message display
│       │   ├── SubjectSelector.jsx # Physics/Chem/Bio/Math tabs
│       │   ├── VoiceInput.jsx   # Microphone button + recording
│       │   ├── QuizModal.jsx    # MCQ quiz popup interface
│       │   ├── WeakTopics.jsx   # Sidebar showing weak topics
│       │   └── Navbar.jsx       # Top navigation bar
│       │
│       ├── pages/
│       │   ├── Home.jsx         # Landing page
│       │   ├── Chat.jsx         # Main tutoring chat page
│       │   └── Quiz.jsx         # Dedicated quiz page
│       │
│       ├── hooks/
│       │   ├── useChat.js       # Chat state management
│       │   ├── useVoice.js      # Voice recording logic
│       │   └── useQuiz.js       # Quiz state management
│       │
│       └── services/
│           └── api.js           # All API calls to backend
│
├── scripts/
│   └── ingest_textbooks.py      # Run once to load PDFs into ChromaDB
│
├── .gitignore
├── README.md
└── docker-compose.yml           # Optional: containerize everything
```

---

## ⚙️ Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| LLM | Groq API (live model auto-selected, default Qwen3.8 27B) | Fast, free inference |
| RAG Framework | LangChain + custom hybrid retriever (BM25 + dense, RRF fusion) | Chain building and retrieval |
| Vector Database | ChromaDB | Store and query embeddings |
| Embeddings | sentence-transformers (paraphrase-multilingual-MiniLM-L12-v2) | Free local embeddings, Urdu + English in one space |
| Voice | Groq whisper-large-v3 (OpenAI Whisper fallback) | Urdu/English transcription |
| Backend | FastAPI + Uvicorn | REST API server |
| Frontend | React + Vite + TailwindCSS | User interface |
| Deployment | Railway (backend) + Vercel (frontend) | Free hosting |

---

## 🔑 Environment Variables

Create a `.env` file in `/backend/`:

```env
GROQ_API_KEY=your_groq_api_key_here
CHROMA_DB_PATH=./data/chroma_db
COLLECTION_NAME=paktutor_textbooks
CORS_ORIGINS=http://localhost:5173,https://your-vercel-url.vercel.app
```

Everything else is optional and documented in `backend/.env.example`: `GROQ_CHAT_MODEL`,
`EMBEDDING_MODEL`, the OCR knobs (`OCR_LANG`, `OCR_PSM`, `OCR_SCALE`), and `OPENAI_API_KEY`
(only a fallback; voice runs on the Groq key).

Get free API keys:
- Groq: https://console.groq.com (completely free, very fast)
- OpenAI: https://platform.openai.com (for Whisper voice only, minimal cost)

---

## 📦 Backend Dependencies

`backend/requirements.txt`:

```txt
fastapi==0.111.0
uvicorn==0.30.0
langchain==0.2.0
langchain-community==0.2.0
langchain-groq==0.1.9
chromadb==0.5.0
sentence-transformers==3.0.0
pypdf==4.2.0
pymupdf==1.24.9
pytesseract==0.3.13
Pillow==10.4.0
cryptography>=43.0.0
python-multipart==0.0.9
openai>=1.99.0
python-dotenv==1.0.1
pydantic==2.7.0
```

---

## 🔨 Implementation Instructions for Each File

> These are the original build instructions the project was scaffolded from. Where they
> disagree with the **RAG pipeline** section below (embedding model, Groq model id, OCR
> settings, retriever design), the RAG pipeline section describes the code as it runs today.

### 1. `backend/ingestion/pdf_loader.py`
- Use `PyPDFLoader` from `langchain_community.document_loaders`
- Load each PDF from `data/textbooks/` folder
- Add metadata to each chunk: `subject`, `source_file`, `page_number`
- Use `RecursiveCharacterTextSplitter` with:
  - `chunk_size=800`
  - `chunk_overlap=100`
  - `separators=["\n\n", "\n", ".", " "]`
- Return list of Document objects with metadata

### 2. `backend/ingestion/embedder.py`
- Use `HuggingFaceEmbeddings` with model `all-MiniLM-L6-v2`
- Create ChromaDB client pointing to `CHROMA_DB_PATH`
- Create or load collection named `COLLECTION_NAME`
- Add documents with their embeddings to ChromaDB
- Include a function to check if collection already has documents (avoid re-embedding)

### 3. `backend/rag/retriever.py`
- Connect to existing ChromaDB collection
- Accept: `query (str)`, `subject (str)`, `top_k (int, default=5)`
- Filter by subject metadata when subject is provided
- Return top_k most relevant chunks with their metadata
- Include similarity scores in return value

### 4. `backend/rag/generator.py`
- Use `ChatGroq` with model `llama-3.1-8b-instant`
- Build this exact system prompt:
```
You are PakTutor, a friendly and helpful AI tutor for Pakistani FSc and Matric students.
You answer questions based ONLY on the provided textbook content.
Always explain concepts simply and clearly.
If the question is in Urdu, respond in Urdu. If in English, respond in English.
If you cannot find the answer in the provided context, say: 
"I could not find this in the textbook. Please ask your teacher or check chapter X."
Never make up information. Always be encouraging and supportive.
Format your answers with:
1. Direct answer first
2. Simple explanation
3. A helpful example if relevant
```
- Accept: `question (str)`, `context (list of chunks)`, `subject (str)`
- Return: `answer (str)`

### 5. `backend/rag/chain.py`
- Combine retriever + generator into one function `ask_question()`
- Accept: `question`, `subject`, `session_id`
- Call retriever → get chunks → call generator → return answer
- Also return: `sources (list)` showing which textbook pages were used
- Log each question-answer pair for topic tracking

### 6. `backend/agents/quiz_agent.py`
- Use `ChatGroq` with this system prompt:
```
You are a quiz generator for Pakistani FSc/Matric students.
Generate exactly 5 multiple choice questions on the given topic.
Each question must have 4 options (A, B, C, D) with exactly one correct answer.
Base questions ONLY on Pakistani textbook content.
Return ONLY valid JSON in this exact format:
{
  "topic": "topic name",
  "questions": [
    {
      "id": 1,
      "question": "question text",
      "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
      "correct": "A",
      "explanation": "why this answer is correct"
    }
  ]
}
```
- Accept: `topic (str)`, `subject (str)`, `difficulty (str: easy/medium/hard)`
- Parse JSON response and validate structure
- Return structured quiz object

### 7. `backend/agents/evaluator_agent.py`
- Accept: `questions (list)`, `user_answers (dict)`, `topic (str)`
- Compare user answers to correct answers
- For each wrong answer, generate a simple explanation
- Calculate score as percentage
- Return: `score`, `correct_count`, `total`, `feedback (list)`, `weak_areas (list)`

### 8. `backend/agents/topic_tracker.py`
- Use simple in-memory dictionary keyed by `session_id`
- Track: subjects studied, questions asked, quiz scores per topic
- Function `update_tracker(session_id, topic, score)` 
- Function `get_weak_topics(session_id)` — returns topics where average score < 60%
- Function `get_study_summary(session_id)` — returns full session summary

### 9. `backend/voice/transcriber.py`
- Use OpenAI Whisper API (`whisper-1` model)
- Accept audio file (mp3/wav/webm)
- Set `language=None` (auto-detect Urdu or English)
- Return transcribed text string
- Handle errors gracefully with clear error messages

### 10. `backend/routers/chat.py`
```python
# POST /chat
# Request body:
{
  "question": "string",
  "subject": "physics|chemistry|biology|mathematics",
  "session_id": "string (uuid)"
}
# Response:
{
  "answer": "string",
  "sources": [{"page": int, "subject": "string"}],
  "session_id": "string"
}
```

### 11. `backend/routers/quiz.py`
```python
# POST /quiz/generate
# Request body:
{
  "topic": "string",
  "subject": "string", 
  "difficulty": "easy|medium|hard"
}
# Response: full quiz object with 5 MCQs

# POST /quiz/evaluate
# Request body:
{
  "questions": [...],
  "user_answers": {"1": "A", "2": "C", ...},
  "session_id": "string",
  "topic": "string"
}
# Response: score, feedback, weak areas
```

### 12. `backend/routers/voice.py`
```python
# POST /voice/transcribe
# Request: multipart form with audio file
# Response:
{
  "transcript": "string",
  "language_detected": "urdu|english"
}
```

### 13. `backend/main.py`
- Create FastAPI app with title "PakTutor AI API"
- Add CORS middleware allowing frontend origin
- Include all routers with prefixes: `/api/chat`, `/api/quiz`, `/api/voice`, `/api/tracker`
- Add root endpoint returning `{"status": "PakTutor AI is running"}`
- Run with uvicorn on port 8000

### 14. `scripts/ingest_textbooks.py`
- Script to run ONCE before starting the server
- Load all PDFs from `backend/data/textbooks/`
- Process each subject separately with subject metadata
- Print progress: "Loading Physics... ✓ 1,247 chunks embedded"
- Print total chunks at end
- Check if already embedded to avoid duplicate work

---

## 🖥️ Frontend Implementation Instructions

### 15. `frontend/src/App.jsx`
- Set up React Router with routes:
  - `/` → Home page
  - `/chat` → Chat page
  - `/quiz` → Quiz page
- Wrap with a simple context provider for session_id (generate UUID on first load, store in localStorage)

### 16. `frontend/src/pages/Home.jsx`
- Clean landing page with:
  - PakTutor AI logo and tagline in both Urdu and English
  - "Start Studying" button → navigates to `/chat`
  - 3 feature cards: "Ask in Urdu or English", "Practice with Quizzes", "Track Your Progress"
  - Subject icons for Physics, Chemistry, Biology, Math
- Use TailwindCSS with green and white color scheme (Pakistan flag inspired)

### 17. `frontend/src/components/ChatWindow.jsx`
- Main chat interface with:
  - `SubjectSelector` tabs at top (Physics/Chemistry/Biology/Math)
  - Scrollable message area showing `MessageBubble` components
  - Input area at bottom with text field + send button + `VoiceInput` button
  - Loading spinner while waiting for API response
  - "Sources" section below each answer showing which textbook pages were used
- Auto-scroll to bottom on new message
- Disable input while loading

### 18. `frontend/src/components/VoiceInput.jsx`
- Microphone button that toggles recording
- Use browser's `MediaRecorder` API to capture audio
- Show recording indicator (red pulsing dot) while recording
- On stop: send audio blob to `/api/voice/transcribe`
- On success: populate text input with transcript
- Handle browser permission errors gracefully

### 19. `frontend/src/components/QuizModal.jsx`
- Modal popup showing one question at a time
- Display: question number, question text, 4 option buttons (A/B/C/D)
- On answer selection: highlight selected, show correct/incorrect
- Show explanation after answering
- Progress bar at top (Question 3 of 5)
- Final screen: score percentage, "Well done!" or "Keep practicing!"
- "View Weak Topics" button at end

### 20. `frontend/src/components/WeakTopics.jsx`
- Sidebar or bottom panel
- Show list of topics where student scored below 60%
- Each topic has a "Practice Quiz" button
- Color coding: red (< 40%), yellow (40-60%), green (> 60%)
- "No weak topics yet — keep studying!" when empty

### 21. `frontend/src/services/api.js`
- Base URL from environment variable `VITE_API_URL`
- Export these functions:
  - `sendMessage(question, subject, sessionId)`
  - `generateQuiz(topic, subject, difficulty)`
  - `evaluateQuiz(questions, userAnswers, sessionId, topic)`
  - `transcribeVoice(audioBlob)`
  - `getWeakTopics(sessionId)`
- All functions use `fetch` with proper error handling
- Return parsed JSON or throw descriptive error

---

## 🚀 Day-by-Day Build Plan

### DAY 1 — Core RAG Backend (8-10 hours)

**Morning (4 hours):**
1. Set up project folder structure exactly as shown above
2. Install all backend dependencies: `pip install -r requirements.txt`
3. Download 2 textbook PDFs (Physics + Chemistry FSc Part 1 from ptbb.punjab.gov.pk)
4. Build `pdf_loader.py` and `embedder.py`
5. Run `scripts/ingest_textbooks.py` — verify chunks are stored in ChromaDB

**Afternoon (4 hours):**
6. Build `retriever.py` — test retrieval with sample questions in terminal
7. Build `generator.py` — test LLM response with retrieved context
8. Build `chain.py` — connect retriever + generator
9. Build `routers/chat.py` and `main.py`
10. Test with curl or Postman: `POST /api/chat` with a Physics question

**Evening (2 hours):**
11. Build `quiz_agent.py` and `evaluator_agent.py`
12. Build `routers/quiz.py`
13. Test quiz generation in Postman
14. Fix any bugs

**End of Day 1 Goal:** Backend fully working. You can ask questions and get quiz via API.

---

### DAY 2 — Frontend + Voice + Deploy (8-10 hours)

**Morning (4 hours):**
1. Set up React + Vite + TailwindCSS: `npm create vite@latest frontend -- --template react`
2. Install: `npm install react-router-dom axios uuid`
3. Build `services/api.js`
4. Build `Home.jsx` — simple landing page
5. Build `SubjectSelector.jsx` and `MessageBubble.jsx`
6. Build `ChatWindow.jsx` — connect to backend `/api/chat`
7. Test: open browser, ask a question, see answer

**Afternoon (3 hours):**
8. Build `VoiceInput.jsx` — microphone recording
9. Build `quiz_agent` router connection
10. Build `QuizModal.jsx` — full quiz flow
11. Build `WeakTopics.jsx`
12. Test full flow: ask question → generate quiz → see score → see weak topics

**Evening (3 hours):**
13. Add Urdu font support (Google Fonts: Noto Nastaliq Urdu)
14. Polish UI — make it look clean and professional
15. Deploy backend to Railway.app (free)
16. Deploy frontend to Vercel (free)
17. Test live URLs — make sure everything works
18. Record 2-minute demo video showing Urdu voice query working

**End of Day 2 Goal:** Live deployed app with working URL you can share immediately.

---

## 📊 Metrics to Track (for CV bullets)

Track these from day one so you have real numbers:

- Total textbook pages embedded
- Total chunks in vector store
- Average response time (should be under 3 seconds with Groq)
- Number of unique users (share with friends immediately)
- Number of questions answered
- Number of quizzes generated
- Most popular subject

Add a simple `/api/stats` endpoint returning these numbers.

---

## 📝 CV Bullets This Project Produces

Once built, use these bullets on your CV:

```
• Built PakTutor AI — a bilingual RAG tutoring system trained on 1,000+ pages of Pakistani 
  FSc/Matric textbooks, supporting voice queries in Urdu and English with sub-3s response time.

• Implemented agentic quiz generation pipeline producing topic-specific MCQs with automated 
  answer evaluation and weak-topic tracking across Physics, Chemistry, Biology, and Mathematics.

• Deployed full-stack AI tutoring platform (FastAPI + React + ChromaDB) serving [X] student 
  queries across [Y] active users within [Z] days of launch.
```

Fill in X, Y, Z with real numbers once you have users.

---

## 🔗 Free Resources

- **Textbooks:** https://ptbb.punjab.gov.pk (official Punjab textbooks, free PDF download)
- **Groq API (free):** https://console.groq.com
- **ChromaDB docs:** https://docs.trychroma.com
- **LangChain RAG guide:** https://python.langchain.com/docs/tutorials/rag
- **Railway deployment:** https://railway.app
- **Vercel deployment:** https://vercel.com

---

## ⚠️ Common Issues and Fixes

| Issue | Fix |
|-------|-----|
| ChromaDB collection not found | Run `ingest_textbooks.py` first |
| Groq rate limit error | Add `time.sleep(1)` between batch requests |
| Voice not working in browser | Must use HTTPS in production (Vercel handles this) |
| Urdu text displaying incorrectly | Add `dir="auto"` attribute to message elements |
| CORS error from frontend | Check `CORS_ORIGINS` in `.env` matches your Vercel URL |
| PDF text extraction empty | Some PDFs are image-based — use OCR version of textbooks |

---

## 🎯 Cursor Instructions

When giving this README to Cursor, use this prompt:

```
Read this README completely before writing any code. 
Build this project exactly as specified:
1. Create all folders and files as shown in the project structure
2. Implement each file following the exact instructions in the README
3. Use the exact tech stack specified — do not substitute libraries
4. Build backend first, test it works, then build frontend
5. Make sure CORS is configured so frontend can talk to backend
6. Add comments in every file explaining what each function does
7. Use environment variables for all API keys — never hardcode them
Start with: backend/ingestion/pdf_loader.py
```

---

## Local run & smoke test (dev)

From the repository root (`Ai_tutor/`):

**Backend (FastAPI)**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -U pip setuptools wheel
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
cp .env.example .env         # then put real keys in .env
cd ..
export PYTHONPATH="$(pwd)"
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend (Vite)**

```bash
cd frontend
cp .env.example .env.local   # set VITE_API_URL if backend is not localhost:8000
npm install
npm run dev
```

**Quick API checks**

```bash
curl http://localhost:8000/
curl http://localhost:8000/api/stats
curl "http://localhost:8000/api/tracker/weak-topics?session_id=demo"
```

`POST /api/chat`, quiz, and voice need valid `GROQ_API_KEY` / `OPENAI_API_KEY` in `backend/.env`.

**OCR ingestion (scanned/image PDF textbooks)**

Pakistani textbook PDFs are often scanned photos. Install Tesseract (English + Urdu) and Python OCR deps, then ingest:

```bash
sudo apt-get update
sudo apt-get install -y tesseract-ocr tesseract-ocr-urd

cd backend && source .venv/bin/activate
pip install pymupdf==1.24.9 pytesseract==0.3.13 Pillow==10.4.0
cd ..

# 1) Smoke-test OCR on one page (should print hundreds of characters, not empty)
PYTHONPATH=. backend/.venv/bin/python backend/test_ocr.py

# 2) Full ingest (15–30+ minutes for a full book; uses OCR per page when native text is empty)
PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force

# 3) Verify retrieval
PYTHONPATH=. backend/.venv/bin/python backend/test_rag.py
```

Name PDFs `<subject>_<class>.pdf` (for example `chemistry_10.pdf`) in `backend/data/textbooks/` (e.g. `physics_9.pdf`). MCQ pages are tagged with `content_type: mcq` in metadata for better retrieval.


---

## 🔍 RAG pipeline

The retrieval pipeline is the part that decides whether a student gets their answer or a
shrug. It is built around four ideas.

**1. OCR once, cache forever.** Punjab board PDFs are scans with no text layer, so every
page costs seconds of Tesseract time. `backend/ingestion/ocr_cache.py` stores page text in
`backend/data/ocr_cache/` keyed by file size and OCR settings. Re-chunking and re-embedding
then take seconds instead of half an hour. The tuned defaults (`--psm 4`, 3.5x render,
`-l eng`) beat the earlier `--psm 6 -l eng+urd` on these scans: they drop the decorative
margin noise that produced garbage tokens. Set `OCR_LANG=eng+urd` for Urdu-medium books.

**2. Units derived from evidence, not from a sticky regex.**
`backend/ingestion/unit_map.py` collects heading-strength matches for "UNIT n" / "CHAPTER n",
requires unit start pages to increase monotonically, and repairs boundaries using the
running header title when an opening page OCR'd badly. The previous detector matched loose
patterns like `ch 3` anywhere on a page and made the last hit sticky, which tagged a whole
221-page book as only units 1 and 4 and made every unit-filtered question fail.

**3. Hybrid retrieval with a relaxation ladder.** `backend/rag/retriever.py` runs a dense
vector search and a BM25 keyword search (`backend/rag/lexical.py`, no extra dependency) and
fuses the rankings with Reciprocal Rank Fusion. Dense search finds paraphrases; BM25 finds
the exact textbook wording students type. Filters are then tried from specific to general:

```
unit N + content type  ->  unit N  ->  content type  ->  subject  ->  whole library
```

The first rung with hits wins, and the answer says when it came from a relaxed filter. The
old retriever applied one hard filter and returned nothing when its guess was wrong.

**4. One index, eight books.** Class 9 and class 10 both number their units from 1, so
every chunk carries a `grade` alongside subject and unit, taken from the filename
(`physics_10.pdf`). The app sends the student's class with each question, and a class named
in the question itself ("class 10 unit 3 MCQs") overrides the selector. The relaxation
ladder holds the class as long as it can and only crosses into the other year as a last
resort, because answering a class 9 question from the class 10 book is worse than answering
broadly from the right year.

**5. Listing questions are answered by page order.** "Unit 4 MCQs" is a request for a block,
not for the single most similar passage, so those queries read the unit's MCQ chunks in page
order instead of by similarity score.

### What is indexed today

| Book | Class | Chunks | Units | MCQs |
|---|---|---|---|---|
| physics_9.pdf | 9 | 799 | 1-9 | 109 |
| chemistry_9.pdf | 9 | 799 | 1-19 | 102 |
| biology_9.pdf | 9 | 582 | 1-10 | 77 |
| mathematics_9.pdf | 9 | 783 | 1-11 | 102 |
| physics_10.pdf | 10 | 1501 | 10-21 | 141 |
| chemistry_10.pdf | 10 | 651 | 1-13 | 138 |
| biology_10.pdf | 10 | 744 | 1-11 | 128 |
| mathematics_10.pdf | 10 | 920 | 1-9 | 109 |

All eight are National Book Foundation model textbooks on National Curriculum 2022-23, the
edition Federal Board schools use. The class 10 physics book continues numbering from class
9 and prints its units as 10 to 21, so a student asking for "unit 3" means unit 12; the
retriever maps that by ordinal position and logs when it does.

Objective sections are worded differently by publisher. Physics and biology print
"Multiple Choice Questions" with `A.`-`D.` options; chemistry and mathematics print
"Encircle the correct answer" with `(a)`-`(d)` and roman numerals, and their scans often
lose the question numbers entirely, so those pages are split on option groups instead.

### Commands

```bash
# 1. OCR every PDF once (writes backend/data/ocr_cache/)
PYTHONPATH=. backend/.venv/bin/python -m backend.ingestion.ocr_cache

# 2. Chunk, tag units, and embed
PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force

# 3. Measure retrieval quality (recall@k, unit accuracy, empty rate)
PYTHONPATH=. backend/.venv/bin/python -m backend.eval.run_eval

# Regenerate the question set used by the eval (LLM-written from real passages)
PYTHONPATH=. backend/.venv/bin/python -m backend.eval.build_goldset --size 20
```

`GET /api/stats` reports what is actually indexed: pages, chunks, units, content types, the
embedding model, and a warning when the store was built with a different model than the one
configured. That warning matters because both models emit 384-dimension vectors, so a
mismatch degrades silently instead of raising.

### Measured results

Numbers from `backend/eval/run_eval.py` on `physics_9.pdf` (33 cases: 18 concept questions
written by the LLM from real passages, 9 unit-listing requests, 6 Urdu translations).
"Before" is the previous pipeline: sticky-regex units, dense-only retrieval, English-only
embeddings.

| Metric | Before | After |
|---|---|---|
| Units tagged in the index | 2 of 9 | 9 of 9 |
| MCQ chunks indexed | 17 | 108 |
| Unit-listing accuracy | 22% | 100% |
| Queries returning nothing | 26% | 0% |
| Concept recall@8 | 100% | 100% |
| Urdu recall@8 (same chunks, embedding model swapped) | 67% | 83% |
| Retrieval latency, warm | multi-second (model reloaded per query) | 15-80 ms |
| Re-ingest after a chunking change | 23 minutes (re-OCR) | ~90 seconds (cached OCR) |

Concept recall was already strong, so the honest summary is that the rebuild fixed unit
targeting, empty results, Urdu, and speed rather than basic passage lookup. The largest
single fix was not in retrieval at all: the configured Groq model had been decommissioned,
so every answer failed before retrieval quality could matter.

### When answers look wrong

| Symptom | Cause | Fix |
|---|---|---|
| Every answer fails with a model error | Groq retired the configured model id | Leave `GROQ_CHAT_MODEL` unset to use the fallback list, or set a live id from `https://api.groq.com/openai/v1/models` |
| Answers ignore the unit you asked for | Units mis-tagged at ingest | Re-run ingestion and check the `units detected` line it prints |
| Results are irrelevant after changing `EMBEDDING_MODEL` | Index built with the old model | `scripts/ingest_textbooks.py --force` |
| Retrieval returns nothing at all | Empty or missing collection | Run the ingest command above; `GET /api/stats` shows the chunk count |


---

## 🎨 The student-facing app

The interface is built for a 14 to 16 year old on a mid-range Android phone, studying at
night, switching between Urdu and English.

**The layout is a chat app, not a dashboard.** A fixed left rail holds everything that is
not the conversation: New chat, the book picker (class and subject), the book's contents, the
list of past sessions grouped by Today, Yesterday, This week and Earlier, and a link to
practice. The conversation gets the entire rest of the screen, with a slim header naming the
book and a composer pinned at the bottom. On a phone the rail becomes a drawer behind the
menu button, and the chat is full screen.

**Navigation follows the book, not the app.** The contents list in the sidebar holds the real units of the
student's own textbook, pulled from `GET /api/units?subject=physics&grade=9`, with the unit
number, title, page range, and how many MCQs the book prints in it. Tapping a unit offers
the four things a student actually asks for: explain it, its MCQs, its short questions, and
its numericals solved.

**Every answer is checkable.** Answers carry the red margin rule of a school register, and
under each one sit page tags such as `p.32 · u1`. A student can open the paper book at that
page and read the same lines.

**Urdu is set properly.** Message text is script-detected, and Urdu renders in Noto Nastaliq
Urdu, right to left, with the extra line height Nastaliq needs. Latin text is unaffected.

**State a student expects to persist, persists.** Class, subject, and the conversation for
each book are kept in the browser, so a refresh mid-revision loses nothing. Quiz scores and
weak topics live server-side in SQLite (`backend/data/paktutor.db`), so progress survives a
server restart. That was previously a dictionary in memory.

**Reading design.** Answers are study text, so they are set in a serif (Newsreader) at a
68-character measure with a type scale that separates a step heading from the sentence under
it, numbered steps carry hanging numerals, and display formulas sit in their own tinted band
that scrolls sideways rather than colliding with the paragraph below.

**The margin.** On a wide screen each answer gets a margin column beside it, the way a
textbook puts figures and references beside the text: the page thumbnails, the page numbers
and the listen control live there, and the column follows you as you read. Below 1280px it
folds back under the answer.

**Text that survives a model's habits.** Models indent continuation lines inside formulas,
and four leading spaces make markdown render the rest of an answer as a black code block.
Indentation is trimmed outside fenced blocks, so prose stays prose.

**Maths that survives a model's habits.** Models emit `\[ ... \]`, `\( ... \)` and `$$ ... $$`
interchangeably, and often write aligned working with `&` but forget `\begin{aligned}`. The
client normalises all of it, puts the body on its own line (text sharing the opening `$$`
line is read as a fence label and silently dropped), repairs missing alignment environments,
and renders with errors contained so one bad formula cannot take an answer down.

**Day and night.** Every colour in the app is a CSS variable, so the theme switches by
swapping tokens rather than by scattering dark variants through the components. The control
sits at the foot of the sidebar with three settings: Day, Night, and Auto, which follows the
phone's own setting and reacts the moment that changes. The choice is applied by a small
script before the first paint, so a student opening the app at night never gets a white flash.

Two details make night mode work rather than merely invert. The board green lifts so it still
reads as the accent against a dark ground, and the scanned textbook pages are dimmed a little
in the thumbnails, since white paper glares out of a dark screen; the full-size page view
stays untouched so it can still be read closely. Diagrams redraw in their own dark palette
when the theme changes.

**Palette and type.** Bottle green of a school board, printed paper, a highlighter yellow
reserved for practice, and the teacher's red pen for mistakes and the answer's margin rule.
Schibsted Grotesk for interface chrome, Newsreader for tutor prose, JetBrains Mono for unit
numbers and page references, Noto Nastaliq Urdu for Urdu.

### Voice, both ways, at no cost

**Listening** uses Groq's `whisper-large-v3` on the free tier, with the same key as the
tutor, so Urdu and English are both transcribed.

**Speaking** uses the speech engine already built into the student's phone through the
browser's `speechSynthesis`. Nothing is sent anywhere, nothing is billed, and it works
offline. The voice is chosen from the answer's script: an Urdu voice for Urdu, falling back
to Hindi, which reads Urdu acceptably, then to English. Markdown, LaTeX and page tags are
stripped before speaking so the student hears sentences, not symbols.

**Voice mode** joins the two. With it on, the microphone sends the question the moment the
student stops talking, and the answer is read aloud as it arrives. A student can revise
without touching the keyboard, which matters when the question is in Urdu.

### The tutor remembers the thread

Each answer is generated with the last few turns of the same session replayed above the
question, so "the last numerical", "explain that again" and "what about its SI unit" mean
something. Two details make this work in practice.

**Follow-ups stay in the same unit.** A question like "explain the last numerical" names no
unit, so retrieval used to spread across every chapter and answer about a different topic
entirely. The unit is now taken from what the previous answer cited, so the thread stays put.

**Long answers keep their ending.** Replayed turns are shortened from the middle, never the
end, because the last problem of an exercise lives in the last paragraph, and cutting the
tail is what made "the last one" get answered as "the first one".

**One problem means one problem.** When a student points at a single item, by "last",
"first", or "problem 3", the answer restates that problem, solves it slowly, adds a second
example of the same type, and draws it, instead of re-solving the whole exercise.

### Saved study sessions

Every exchange is written to `conversations` and `conversation_messages` in
`backend/data/paktutor.db`, titled by the first question and grouped by book. The Past
sessions drawer lists them with subject, class, question count and how long ago, and
reopening one loads its messages, sources and all, then continues in the same thread. A
session can only be read or deleted by the student who created it.

### Teaching, not answering

The tutor prompt teaches in a fixed order: the idea in one line, the explanation, the formula
with every symbol named, a worked example using the book's own numbers, the mistake students
actually make, and one question to check understanding. Sections it cannot support from the
textbook are dropped rather than padded.

Formulas are written in LaTeX and rendered with KaTeX, so $F = ma$ and worked calculations
appear as mathematics rather than plain text.

### Auditing what a student actually receives

`backend/eval/audit.py` sends a matrix of real prompts through the live API and checks each
answer: is it grounded in the passages it was given (an LLM judge compares the two), does it
cite pages that were never retrieved, does a class 9 question get answered from the class 10
book, and does an out-of-syllabus question get declined rather than improvised. It also
exercises the other endpoints and prints per-book unit and question coverage.

```bash
PYTHONPATH=. backend/.venv/bin/python -m backend.eval.audit --out /tmp/audit.json
PYTHONPATH=. backend/.venv/bin/python -m backend.eval.audit --only trap-figure,urdu-concept
```

The audit found and fixed five real defects: reasoning tags reaching the student, invented
readings for figures the tutor cannot see, a nonexistent unit answered from seven other
units, an unhandled daily-quota error, and exercise sections lost because a page could only
carry one content type.

### Exercise pages are stacked, so pages are split by heading

A unit's exercise page prints MCQs, then short questions, then numericals, one after another.
Classifying the page as a whole kept only the first section and dropped the rest, which is why
chemistry had no short questions indexed at all. Pages are now cut at their headings and each
section is indexed on its own terms.

### Exercise pages are re-read by a vision model

Theory pages survive imperfect scanning, because retrieval only needs the gist. Exercise
pages do not. Tesseract drops superscripts, so the book's `469.3 × 10^5 m` came out as
`469.3 x 10°m`, and a numerical problem with a mangled exponent cannot be solved by anyone.

`scripts/enhance_exercise_pages.py` re-reads the pages students quote from, the MCQs, the
short questions and the numericals, using Groq's Qwen vision model on the same free key, and
rewrites those entries in the OCR cache. It is a one-off pass of roughly 155 pages across the
eight books, it remembers which pages are done, and it backs off when the free tier rate
limits it.

```bash
# after the OCR step, before ingesting
PYTHONPATH=. backend/.venv/bin/python scripts/enhance_exercise_pages.py
PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force
```

### Numericals are their own kind of question

Every unit ends with a page headed "Numerical Response Questions", and students ask for it by
name. That page is now classified as `numericals`, split into one chunk per problem, matched
by questions containing "numerical" or "numericals", and answered by solving each problem in
full: formula, substitution with units, then the answer. Where a problem depends on reading a
figure, the tutor says so and points at the page image shown below the answer.

### The tutor draws

Two kinds of drawing come back inside an answer, and both are free.

**Diagrams.** For a process, cycle, classification or chain the tutor writes a ```mermaid
block, rendered in the browser with Mermaid, loaded only when an answer actually contains a
diagram. Model-written labels are quoted before rendering, since Mermaid rejects brackets and
commas inside an unquoted label and models write "ATP formed (photophosphorylation)"
constantly. If a diagram still cannot draw, its source is shown rather than nothing.

**Graphs.** For any relationship between two quantities, a distance-time graph, a cooling
curve, force against extension, the tutor writes a ```graph block holding JSON, drawn as
inline SVG by `GraphBlock.jsx` with axes, grid, labelled units and optional annotations. No
charting library, so it costs nothing to load.

Both are required rather than optional when the student asks for a picture or the topic is a
process or a relationship, and the tutor must also explain the drawing in words, because a
student may be listening rather than looking.

### Real diagrams, not generated ones

These textbooks are scans, which means every circuit, ray diagram and apparatus figure is
already a picture on the page. `GET /api/page-image?source_file=&page=&width=` renders the
cited page as a compressed JPEG, cached on disk, about 30 KB at thumbnail width and 110 KB
at reading width. Answers show the pages they came from underneath, and tapping one opens it
full size. The tutor is told it cannot see the pictures but the student can, so it says what
to look for on that page instead of inventing what a figure shows.

### API additions

| Endpoint | Purpose |
|---|---|
| `GET /api/units?subject=&grade=` | The contents list of one book: units, titles, page ranges, MCQ counts. The class is required, since both classes number units from 1. |
| `GET /api/stats` | Now reports books indexed, classes, content types, embedding model, and a warning if the index and model disagree. |
| Rate limit | 60 questions per hour per client, because the free tier has one daily token budget shared by everyone on the server. |
| CORS | Localhost plus private network addresses, so a phone on the same wifi is not blocked. |
| `GET /api/tracker/weak-topics` | Backed by SQLite, so it survives restarts and reports attempts per topic. |
| `GET /api/page-image?source_file=&page=&width=` | The cited textbook page as a compressed JPEG, cached on disk. |
| `GET /api/conversations?session_id=` | The student's saved study sessions, newest first. |
| `GET /api/conversations/{id}?session_id=` | One saved session with its messages and sources. |
| `DELETE /api/conversations/{id}?session_id=` | Deletes a saved session. |
| `POST /api/chat` | Now takes and returns `conversation_id`, so turns join one saved session. |

---

*Built for Pakistani students. Made with ❤️ by M. Taskeen Ikhlas*

---

## 📝 Question bank — real board questions, nothing generated

The test system is built on questions that already exist. Nothing in the bank was
written by a language model.

**Where the questions come from**

| Source | What it gives | Cost |
| --- | --- | --- |
| FBISE model question papers (14 documents, 2024 and 2025, all eight subject-grades) | The exact paper pattern, marks, OR choices, SLO codes and cognitive levels | Free, published by the board |
| National Book Foundation textbook exercises | Chapter-level MCQs, short questions and numericals, read from both the search index and the exercise pages themselves | Already ingested |

The bank holds **1,749 questions**: 362 from the board's papers, 1,387 from the textbooks.
Questions are typed from the heading they were printed under, so an extended response
question is not filed as a short one.
Every paper is a fresh draw from it, not a fixed set.

Commercial guides and keybooks are deliberately **not** used: their solutions are
the product being sold, and their error rate is high.

**Pipeline**

```bash
# 1) Download the board's model papers (writes backend/data/model_papers/ + manifest.json)
backend/.venv/bin/python scripts/fetch_model_papers.py

# 2) Parse the papers, harvest the textbook questions, match them to chapters
backend/.venv/bin/python scripts/build_question_bank.py

# 3) Work out the answer keys (resumable; stops cleanly on the daily token limit)
backend/.venv/bin/python scripts/key_question_bank.py
backend/.venv/bin/python scripts/key_question_bank.py --verify   # re-check doubtful keys

# 4) Repair pages where the transcription model wrote commentary instead of the page
backend/.venv/bin/python scripts/repair_polluted_pages.py --dry-run
backend/.venv/bin/python scripts/repair_polluted_pages.py
```

Papers written for the retired 2006 curriculum are detected and skipped. Rebuilding
the bank carries existing answer keys forward, so step 3 is never repeated for free.

**What a bank entry holds**

```json
{
  "id": "physics_9_2024_framework-Bi-first",
  "origin": "model_paper",
  "kind": "short",
  "text": "Differentiate between precision and accuracy",
  "marks": 3, "marks_label": "03",
  "section": "B", "part": "i", "choice": "first",
  "slo_code": "P-09-A-18", "cognitive_level": "U",
  "unit": 1, "unit_title": "Physical Quantities and Measurement",
  "source": "FBISE model question paper 2024",
  "source_page": 29, "bbox": [72.0, 310.4, 540.0, 348.7],
  "text_confidence": "ok", "references_figure": false
}
```

`bbox` and `source_page` let the app show a question exactly as the board printed
it, which matters for mathematics and for anything that refers to a diagram.

**Endpoints**

```
GET  /api/papers/summary                       # what the bank holds
GET  /api/papers/units?subject=&grade=         # chapters that can be tested
POST /api/papers/build  {subject, grade, unit?, seed?, seen?}
POST /api/papers/mark   {subject, grade, answers, seed?, session_id?, unit?, written_marks?}
GET  /api/papers/attempts?session_id=&subject=&grade=
GET  /api/papers/progress?session_id=&subject=&grade=
```

`seen` carries the ids from the paper just sat, so "New paper" avoids repeating them
where the bank has the material. Every paper also shows its options in its own order,
derived from the paper's `seed`, so a question met twice does not have its answer in
the same place; `mark` takes that seed back and translates the student's letter before
comparing. Questions whose options refer to one another ("both a and b", "all of the
above") are left in their printed order. `build` returns a paper in the board's structure — Section A objective, Section B
short response with OR choices, Section C extended response — and reports
`generated_questions: 0`. Where the bank cannot fill a section, the paper says so
in `notes` rather than padding it.

`/api/quiz/generate` now serves bank questions first and only falls back to
generation when fewer than five keyed questions match the topic, so quizzes keep
working after the day's free token allowance is spent.

**Attempts and progress**

Marking a paper with a `session_id` files it in `paper_attempts` (same SQLite database as
chat history). `progress` reads every attempt back and reports the student's record chapter
by chapter, weakest first — the order they should revise in.

**Why the exam screen looks the way it does**

The design follows published guidance on assessment interfaces and screen reading rather
than taste:

- **One question at a time.** Guidance on delivering online exams recommends it: a single
  question per screen lowers the load the interface itself imposes and keeps attention on
  the question rather than the eleven below it. The numbered grid above the question is
  the board's own answer sheet in miniature, and doubles as visible progress.
- **Sans-serif at 16px, line height around 1.5.** Readability guidance puts body text at a
  16px minimum with 120-150% leading, and favours sans-serif on screens. The exam text was
  a serif at 15px and has been changed. The tutor's long-form explanations stay serif —
  that is reading, not answering.
- **Contrast at 4.5:1 or better everywhere.** Checked in both themes; the lowest pairing is
  4.83:1. The light theme's muted grey failed at 3.50:1 and was darkened.
- **Line length inside 45-72 characters**, which the prose measure already held.

**On screen**

`/papers` in the app. The result reads like a marked script: the score in red pen at the top
right, a tick or cross in the margin of every question, the wrong choice in red and the right
one in green, then a bar for each chapter showing where the marks went and buttons to take a
weak chapter back to the tutor.

A countdown sits under the masthead, using the board's own allowance — 20 minutes for the
12-mark objective section and 2 hours 40 for the 48 marks of written work, which comes to
three hours for a full paper. It never submits by itself; running out of time is information,
not a punishment.

The student picks a full paper or one chapter, and gets it laid out the
way the board prints one: a masthead, banded section headings, marks in the right margin,
roman-numeral parts, and the two alternatives of a choice separated by OR. Objective answers
are marked on the server — the build response never carries the answer key — and the result
names the chapters to go back to. A paper can be linked directly: `/papers?scope=full` or
`/papers?chapter=3`.

**Honest limits**

- The board publishes no answer keys. MCQ keys are worked out and stored with
  `answer_source`, `answer_confidence` and a `needs_review` flag; they are never
  presented as board-verified.
- Mathematics equations are typeset glyph by glyph, so some stems extract poorly.
  Those carry `text_confidence: "low"` and should be shown from the page image.
- Questions that depend on a diagram carry `references_figure: true` and are kept
  out of auto-marked quizzes. Where OCR destroyed the diagram itself, the question is
  dropped at build time rather than shown as pipes and dashes.
- Sections B and C are answered on screen but not marked yet. That needs the exam
  engine, where a model marks written work against the textbook.
- Variety is uneven. Two freshly built papers share roughly 4 of 12 objective questions,
  3 to 8 of 20 short questions and 1 to 3 of 6 extended questions in physics, biology and
  chemistry 10. Mathematics has one board paper per grade and prints no short or long
  sections at all, so its Section B repeats almost entirely; chemistry 9 prints no long
  section either, so its Section C does the same. Both need the page-crop approach or a
  vision re-read of the equation-heavy pages.

---

## 🚀 Deploying

The repository holds the code. It does not hold the textbooks, the board's PDFs, the
search index or the question bank, for two reasons: the index alone is 266 MB, and the
question bank carries the textbooks' own wording, which is not ours to republish.

So a deployment has two halves: ship the code, then build the data on the server once.

**What the server needs on disk**

| Path | Size | How it gets there |
| --- | --- | --- |
| `backend/data/textbooks/*.pdf` | 236 MB | Copied to the server; not in the repository |
| `backend/data/chroma_db/` | 266 MB | Built by `scripts/ingest_textbooks.py` |
| `backend/data/ocr_cache/` | 3 MB | Built during ingestion |
| `backend/data/model_papers/` | 122 MB | `scripts/fetch_model_papers.py` downloads from FBISE |
| `backend/data/question_bank/` | 1.3 MB | `scripts/build_question_bank.py` |
| `backend/data/page_images/` | 36 MB | Rendered on demand and cached |

**First run on a fresh server**

```bash
python -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt
cp backend/.env.example backend/.env      # then put the real GROQ_API_KEY in it

# 1) index the books (30-60 minutes; OCR is the slow part)
backend/.venv/bin/python scripts/ingest_textbooks.py

# 2) the board's own papers and the question bank built from them
backend/.venv/bin/python scripts/fetch_model_papers.py
backend/.venv/bin/python scripts/build_question_bank.py

# 3) answer keys (resumable; stops cleanly on the daily token limit)
backend/.venv/bin/python scripts/key_question_bank.py

backend/.venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

**Frontend**

```bash
cd frontend && npm install && npm run build     # dist/ is a static bundle
```

**Reading answers aloud**

The browser's own voice is tried first: it is free, instant and needs nothing installed.
It is also unreliable — Chrome on Linux lists voices it will not play, and some devices
have none. When the browser takes the request and stays silent for two seconds, the
server speaks instead, through the espeak-ng shared library:

```bash
sudo apt install espeak-ng          # only needed if libespeak-ng is missing
```

That path needs no API key, no network and no daily allowance, and it speaks English,
Urdu and Hindi. It is a plain synthesiser rather than a warm voice; the trade is that it
always works. On a phone the browser almost always handles it and the server is never
asked.

Set `VITE_API_URL` to the backend's address at build time, and add that origin to
`CORS_ORIGINS` in `backend/.env`.

**Things that will bite**

- Ingestion needs Tesseract installed (`apt install tesseract-ocr`), and it is the slowest
  step by a wide margin. Run it once and keep `backend/data/` on a persistent disk.
- The embedding model downloads on first use, around 500 MB. After that it is cached and
  the app sets `HF_HUB_OFFLINE` so a cold start does not wait on the network.
- `backend/data/` must survive restarts. On a platform with an ephemeral filesystem, put
  it on a mounted volume or the app will re-index on every deploy.
- The free Groq tier allows 200,000 tokens a day across everything. Answer keying alone
  spends most of a day's allowance, so run it before opening the app to students.
