import { Route, Routes } from "react-router-dom";
import { SessionProvider } from "./hooks/sessionContext.jsx";
import { Home } from "./pages/Home.jsx";
import { Chat } from "./pages/Chat.jsx";
import { Papers } from "./pages/Papers.jsx";
import { Progress } from "./pages/Progress.jsx";
import { Quiz } from "./pages/Quiz.jsx";
import Notes from "./pages/Notes.jsx";

/**
 * What it does: Mounts session persistence and React Router routes for PakTutor AI.
 * Parameters: none.
 * Returns: JSX application shell.
 */
export default function App() {
  return (
    <SessionProvider>
      <div className="min-h-screen bg-paper text-ink">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/quiz" element={<Quiz />} />
          <Route path="/papers" element={<Papers />} />
          <Route path="/notes" element={<Notes />} />
          <Route path="/progress" element={<Progress />} />
        </Routes>
      </div>
    </SessionProvider>
  );
}
