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
| LLM | Groq API (Llama 3.1 8B) | Fast, free inference |
| RAG Framework | LangChain | Chain building and retrieval |
| Vector Database | ChromaDB | Store and query embeddings |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) | Free local embeddings |
| Voice | OpenAI Whisper API | Urdu/English transcription |
| Backend | FastAPI + Uvicorn | REST API server |
| Frontend | React + Vite + TailwindCSS | User interface |
| Deployment | Railway (backend) + Vercel (frontend) | Free hosting |

---

## 🔑 Environment Variables

Create a `.env` file in `/backend/`:

```env
GROQ_API_KEY=your_groq_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
CHROMA_DB_PATH=./data/chroma_db
COLLECTION_NAME=paktutor_textbooks
CORS_ORIGINS=http://localhost:5173,https://your-vercel-url.vercel.app
```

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
langchain-groq==0.1.3
chromadb==0.5.0
sentence-transformers==3.0.0
pypdf==4.2.0
python-multipart==0.0.9
openai==1.30.0
python-dotenv==1.0.1
pydantic==2.7.0
```

---

## 🔨 Implementation Instructions for Each File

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

*Built for Pakistani students. Made with ❤️ by M. Taskeen Ikhlas*
