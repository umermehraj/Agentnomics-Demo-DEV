// src/AppWrapper.js
import { useState } from "react";
import { Routes, Route } from "react-router-dom";
import HomePage from "./components/HomePage";
import App from "./App";

export default function AppWrapper() {
  // Global/shared state for the app
  const [aiConversation, setAiConversation] = useState([]);
  const [aiQuestion, setAiQuestion] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [showRightPane, setShowRightPane] = useState(true);

  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route
        path="/app"
        element={
          <App
            aiConversation={aiConversation}
            setAiConversation={setAiConversation}
            aiQuestion={aiQuestion}
            setAiQuestion={setAiQuestion}
            sidebarOpen={sidebarOpen}
            setSidebarOpen={setSidebarOpen}
            showRightPane={showRightPane}
            setShowRightPane={setShowRightPane}
          />
        }
      />
    </Routes>
  );
}
