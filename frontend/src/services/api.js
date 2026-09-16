const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

/**
 * What it does: Parses JSON from a fetch Response or throws with status details.
 * Parameters: response (Response) - fetch result from the network.
 * Returns: Promise resolving to parsed JSON body.
 */
async function parseJsonResponse(response) {
  let bodyText = "";
  try {
    bodyText = await response.text();
  } catch (err) {
    throw new Error(`Failed to read response body: ${err.message || err}`);
  }

  if (!response.ok) {
    let detail = bodyText;
    try {
      const parsed = JSON.parse(bodyText);
      detail = parsed.detail ?? JSON.stringify(parsed);
      if (Array.isArray(detail)) {
        detail = detail
          .map((item) => (typeof item === "object" ? item.msg || JSON.stringify(item) : String(item)))
          .join("; ");
      }
    } catch {
      // keep raw text
    }
    throw new Error(`API error ${response.status}: ${detail}`);
  }

  if (!bodyText) {
    return null;
  }

  try {
    return JSON.parse(bodyText);
  } catch (err) {
    throw new Error(`Invalid JSON from server: ${err.message || err}`);
  }
}

/**
 * What it does: Sends a chat question to the RAG backend.
 * Parameters: question (string), subject (string), sessionId (string), grade (number) - chat payload fields.
 * Returns: Promise resolving to the chat API JSON payload.
 */
export async function sendMessage(question, subject, sessionId, grade, conversationId) {
  try {
    const response = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        subject,
        session_id: sessionId,
        grade: grade ?? null,
        conversation_id: conversationId ?? null,
      }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to send chat message.");
  }
}

/**
 * What it does: Requests a generated MCQ quiz for a topic.
 * Parameters: topic (string), subject (string), difficulty (string) - quiz parameters.
 * Returns: Promise resolving to the quiz JSON object from the API.
 */
export async function generateQuiz(topic, subject, difficulty, grade) {
  try {
    const response = await fetch(`${API_BASE}/api/quiz/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic, subject, difficulty, grade: grade ?? null }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to generate quiz.");
  }
}

/**
 * What it does: Submits quiz answers for scoring and weak-topic tracking.
 * Parameters: questions (Array), userAnswers (object), sessionId (string), topic (string).
 * Returns: Promise resolving to evaluation results JSON.
 */
export async function evaluateQuiz(questions, userAnswers, sessionId, topic) {
  try {
    const response = await fetch(`${API_BASE}/api/quiz/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        questions,
        user_answers: userAnswers,
        session_id: sessionId,
        topic,
      }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to evaluate quiz.");
  }
}

/**
 * What it does: Uploads recorded audio for Whisper transcription.
 * Parameters: audioBlob (Blob) - recorded audio from the browser.
 * Returns: Promise resolving to transcript payload JSON.
 */
export async function transcribeVoice(audioBlob) {
  try {
    const formData = new FormData();
    const t = (audioBlob.type || "").toLowerCase();
    const filename = t.includes("wav") ? "audio.wav" : t.includes("mp3") ? "audio.mp3" : "audio.webm";
    formData.append("audio", audioBlob, filename);

    const response = await fetch(`${API_BASE}/api/voice/transcribe`, {
      method: "POST",
      body: formData,
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to transcribe audio.");
  }
}

/**
 * What it does: Saves a note, or a mistake she wants to come back to.
 * Parameters: note (object) - the note's fields, including session_id and kind.
 * Returns: Promise resolving to the saved note.
 */
export async function saveNote(note) {
  try {
    const response = await fetch(`${API_BASE}/api/notes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(note),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "That note could not be saved.");
  }
}

/**
 * What it does: Reads what is in her notebook.
 * Parameters: sessionId (string); filters (object) - subject, grade, unit, kind, search.
 * Returns: Promise resolving to { notes, summary }.
 */
export async function getNotes(sessionId, filters = {}) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== null && value !== undefined && value !== "") {
        params.set(key, String(value));
      }
    });
    const response = await fetch(`${API_BASE}/api/notes?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Your notebook could not be opened.");
  }
}

/**
 * What it does: Changes a note she already wrote.
 * Parameters: noteId (number); changes (object) - including session_id.
 * Returns: Promise resolving to the saved note.
 */
export async function updateNote(noteId, changes) {
  try {
    const response = await fetch(`${API_BASE}/api/notes/${noteId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "That change could not be saved.");
  }
}

/**
 * What it does: Removes a note from the book.
 * Parameters: noteId (number); sessionId (string).
 * Returns: Promise resolving when it is gone.
 */
export async function deleteNote(noteId, sessionId) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    const response = await fetch(`${API_BASE}/api/notes/${noteId}?${params.toString()}`, {
      method: "DELETE",
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "That note could not be deleted.");
  }
}

/**
 * What it does: The notes it is time to be asked about again.
 * Parameters: sessionId (string); filters (object) - subject, grade.
 * Returns: Promise resolving to { due }.
 */
export async function getNotesDue(sessionId, filters = {}) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== null && value !== undefined && value !== "") {
        params.set(key, String(value));
      }
    });
    const response = await fetch(`${API_BASE}/api/notes/review?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Your review could not be loaded.");
  }
}

/**
 * What it does: Records that she has been asked about a note again.
 * Parameters: noteId (number); sessionId (string); recalled (boolean) - did she get it.
 * Returns: Promise resolving to the note with its next date set.
 */
export async function markNoteReviewed(noteId, sessionId, recalled) {
  try {
    const response = await fetch(`${API_BASE}/api/notes/${noteId}/reviewed`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, recalled }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "That review could not be recorded.");
  }
}

/**
 * What it does: Sends a photo of a textbook page and gets back the questions printed on it.
 * Parameters: file (File) - the photo from the camera or gallery; subject (string).
 * Returns: Promise resolving to { transcript, marked, questions }.
 */
export async function readPhoto(file, subject) {
  try {
    const formData = new FormData();
    formData.append("photo", file, file.name || "photo.jpg");
    formData.append("subject", subject || "mathematics");

    const response = await fetch(`${API_BASE}/api/snap/read`, {
      method: "POST",
      body: formData,
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "That photo could not be read.");
  }
}

/**
 * What it does: Fetches weak topics for a learning session.
 * Parameters: sessionId (string) - client session identifier.
 * Returns: Promise resolving to weak-topics JSON payload.
 */
export async function getWeakTopics(sessionId) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    const response = await fetch(`${API_BASE}/api/tracker/weak-topics?${params.toString()}`, {
      method: "GET",
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load weak topics.");
  }
}

/**
 * What it does: Loads the unit list of the student's book, the app's contents page.
 * Parameters: subject (string), grade (number) - which book to read.
 * Returns: Promise resolving to { subject, grade, source_file, units: [...] }.
 */
export async function getUnits(subject, grade) {
  try {
    const params = new URLSearchParams({ subject });
    if (grade) {
      params.set("grade", String(grade));
    }
    const response = await fetch(`${API_BASE}/api/units?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load units.");
  }
}

/**
 * What it does: Lists the student's saved study sessions.
 * Parameters: sessionId (string), subject (string|undefined), grade (number|undefined).
 * Returns: Promise resolving to an array of session summaries.
 */
export async function listConversations(sessionId, subject, grade) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    if (subject) params.set("subject", subject);
    if (grade) params.set("grade", String(grade));
    const response = await fetch(`${API_BASE}/api/conversations?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load your saved sessions.");
  }
}

/**
 * What it does: Reopens one saved session with all of its messages.
 * Parameters: conversationId (number), sessionId (string).
 * Returns: Promise resolving to the session and its messages.
 */
export async function getConversation(conversationId, sessionId) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    const response = await fetch(`${API_BASE}/api/conversations/${conversationId}?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to open that session.");
  }
}

/**
 * What it does: Deletes one saved session.
 * Parameters: conversationId (number), sessionId (string).
 * Returns: Promise resolving when it is gone.
 */
export async function deleteConversation(conversationId, sessionId) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    const response = await fetch(`${API_BASE}/api/conversations/${conversationId}?${params.toString()}`, {
      method: "DELETE",
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to delete that session.");
  }
}

/**
 * What it does: Reports what the question bank holds and where the questions came from.
 * Parameters: none.
 * Returns: Promise resolving to { total, from_board_papers, from_textbooks, books }.
 */
export async function getPaperSummary() {
  try {
    const response = await fetch(`${API_BASE}/api/papers/summary`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load the question bank.");
  }
}

/**
 * What it does: Lists the chapters that can be tested for one book.
 * Parameters: subject (string), grade (number).
 * Returns: Promise resolving to { subject, grade, units: [...] }.
 */
export async function getPaperUnits(subject, grade) {
  try {
    const params = new URLSearchParams({ subject, grade: String(grade) });
    const response = await fetch(`${API_BASE}/api/papers/units?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load the chapters.");
  }
}

/**
 * What it does: Builds a paper of real board and textbook questions.
 * Parameters: subject (string), grade (number), unit (number|null), seed (number|null),
 *   seen (Array) - ids from the paper just sat, which the new one avoids where it can.
 * Returns: Promise resolving to the paper with its sections and marks.
 */
export async function buildPaper(subject, grade, unit, seed, seen) {
  try {
    const response = await fetch(`${API_BASE}/api/papers/build`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        subject,
        grade,
        unit: unit ?? null,
        seed: seed ?? null,
        seen: Array.isArray(seen) ? seen.slice(0, 200) : [],
      }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to build the paper.");
  }
}

/**
 * What it does: Sends the objective answers to be marked on the server.
 * Parameters: subject (string), grade (number), answers (object) - option letter by question id,
 *   seed (number) - the paper's seed, which says what order its options were shown in.
 * Returns: Promise resolving to the marked results and the score.
 */
export async function markPaper(subject, grade, answers, seed, attempt = {}) {
  try {
    const response = await fetch(`${API_BASE}/api/papers/mark`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        subject,
        grade,
        answers,
        seed: seed ?? null,
        session_id: attempt.sessionId ?? null,
        unit: attempt.unit ?? null,
        written_marks: attempt.writtenMarks ?? 0,
        written: attempt.written ?? {},
      }),
    });
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to mark your answers.");
  }
}

/**
 * What it does: Reads how a student is doing in one book, chapter by chapter.
 * Parameters: sessionId (string), subject (string), grade (number).
 * Returns: Promise resolving to overall marks, the trend, and each chapter weakest first.
 */
export async function getPaperProgress(sessionId, subject, grade) {
  try {
    const params = new URLSearchParams({ session_id: sessionId, subject, grade: String(grade) });
    const response = await fetch(`${API_BASE}/api/papers/progress?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load your progress.");
  }
}

/**
 * What it does: Lists the papers this student has already sat.
 * Parameters: sessionId (string), subject (string|undefined), grade (number|undefined).
 * Returns: Promise resolving to { attempts: [...] }, newest first.
 */
export async function getPaperAttempts(sessionId, subject, grade) {
  try {
    const params = new URLSearchParams({ session_id: sessionId });
    if (subject) params.set("subject", subject);
    if (grade) params.set("grade", String(grade));
    const response = await fetch(`${API_BASE}/api/papers/attempts?${params.toString()}`);
    return await parseJsonResponse(response);
  } catch (err) {
    throw new Error(err.message || "Failed to load your past papers.");
  }
}

/**
 * What it does: Asks the server to speak a passage, for devices whose browser will not.
 * Parameters: text (string), language (string) - english, urdu, roman-urdu or hindi.
 * Returns: Promise resolving to a blob URL the page can play, or null when unavailable.
 */
export async function speakOnServer(text, language) {
  const response = await fetch(`${API_BASE}/api/voice/speak`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: String(text || "").slice(0, 6000), language }),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `Server speech failed (${response.status})`);
  }
  return URL.createObjectURL(await response.blob());
}
